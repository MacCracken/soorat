#!/usr/bin/env python3
"""Class G for the hair pipeline (ADR 0003 #7, ADR 0002 #95): the f16 values a conforming device may write for each lit
case of tests/gpu_hair.cyr, derived from the light of Kajiya and Kay (1989) and shaders/hair.wgsl's way to work it out,
never measured. Writes tests/hair_cases.cyr.

    python3 -I -B scripts/oracle/gen_hair.py .           # write tests/hair_cases.cyr
    python3 -I -B scripts/oracle/gen_hair.py . --check   # exit 1 if it is stale or a self-check fails

**The scene** is one hair of two points, −d and d, 8 broad, through the middle of a 16 x 16 rgba16float target: so broad
that it covers all of it. The camera's clip space is (x, y, 1/2 + z/16, 1), the eye is (0, 0, 2^40). Then the hair's
direction, the way to the eye and to a light that is far away are the same at every pixel, and so is the light.

**The rules** are gen_lit.py's (its docstring; its interval arithmetic is imported), and for each case:
- `along` is 2d at both points, exactly, and interpolated within 2^-20 of its components (the one stated assumption).
- `mix` of two equal colours is x (1 − z) + x z: x within the 4 roundings of that.
- An irradiance texel of a uniform cube is within 2^-20 of its value.
- `exp(x)` is within 3 + 2|x| ULP.
- The 16 weights of `fading` are (1 − p), 1, 1, p in x times the same in y: 9 together for every p, but for at most 6
  roundings each. The shadow map holds one depth everywhere, that of a hair as broad as the map (its interpolation again
  within 2^-20), so all 16 are of one value.
- A point or a spot light stands 2^20 away with 2^40 times the light: its direction moves by no more than 2^-18 over the
  picture.
**The exact value** of each case is the same light in real arithmetic (80 digits), from the vectors alone: sines and
cosines of the angles between the hair, the light and the eye. The range must hold it and be at most 8 f16 wide unless
the case says why.

**Single fibres** (2.4.0, ADR 0002 #102). The same for a look with a `fiber`: the exact value is hair.wgsl's formulas
(fiber_light, fiber_sky) in real arithmetic. Those formulas are themselves short forms of the optics of a glass fibre
(n = 1.55), which `fibre_check` works out by its geometry, ray for ray (Marschner and others 2003, §4), and compares:
what leaves the hair on all sides together, from a lamp and from a white sky. Stdlib only.
"""
import os
import sys
from decimal import Decimal as D
from fractions import Fraction as Q

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gen_lit as L  # noqa: E402  (its argv handling reads the same root)
from gen_lit import I, DELTA, add_all, chain, clamp, div, dot, lit, lit_pi, neg, normalize, pow_, rnd, sub  # noqa: E402
from gen_lit import _mul, widen, ulp32  # noqa: E402

ROOT, CHECK = L.ROOT, L.CHECK
OUT = os.path.join(ROOT, "tests", "hair_cases.cyr")
f32 = L.f32
HALF = 65504                              # the largest finite f16
FAR = 2.0 ** 20


def near(x, mag):
    return widen(I(Q(x)), DELTA * Q(mag))


def sqrt0(a):
    """sqrt(max(a, 0)): gen_lit's away from 0; where a may be 0 or less, anything from 0 to its largest."""
    lo, hi = max(a.lo, Q(0)), max(a.hi, Q(0))
    if lo > 0:
        return L.sqrt(I(lo, hi))
    return I(0, L.sqrt(I(hi)).hi) if hi > 0 else I(0)


def pow0(x, y):
    """pow(x, y) for x from 0 on and y > 0: 0 at 0."""
    top = pow_(I(x.hi), y).hi if x.hi > 0 else Q(0)
    return I(pow_(I(x.lo), y).lo if x.lo > 0 else 0, top)


def exp_(x):
    lo, hi = (Q((D(q.numerator) / D(q.denominator)).exp()) for q in (x.lo, x.hi))
    v = I(lo * (1 - L._PAD), hi * (1 + L._PAD))
    return rnd(widen(v, (3 + 2 * x.mag()) * ulp32(v.mag())))


def own(case):
    """How much lighter this hair is than its colour: `own` is 24 bits over 2^24, exact."""
    h = Q(((case["hair"] * 1376312589) % 2 ** 32) >> 8, 2 ** 24)
    return add_all([I(1), rnd(_mul(I(case["variation"]), sub(rnd(_mul(I(2), I(h))), I(1))))])


def light_of(case, place, second):
    """The case's light, or its second one, a directional light that no shadow map is for."""
    if second:
        return dict(case, kind=0, light=case["second"][:3], light_color=case["second"][3:6], intensity=case["second"][6],
                    behind=0.0)
    return case


def reaching(case, place):
    """The unit vector to the light, and what comes of it."""
    kind = case["kind"]
    if kind == 0:
        return [neg(x) for x in normalize([I(x) for x in case["light"]])], I(1)
    to = [sub(I(case["light"][k]), place[k]) for k in range(3)]
    far = L.length(to)
    ldir = [div(x, far) for x in to]
    one = add_all([chain([far, far]), I(1)])
    comes = div(I(1), one)
    if case["range"] > 0:
        ratio = clamp(sub(I(1), pow_(div(far, I(case["range"])), I(4))), 0, 1)
        comes = chain([ratio, ratio], [one])
    if kind == 2:
        c = dot([neg(x) for x in ldir], normalize([I(x) for x in case["spot"]]))
        inner, outer = I(case["cones"][0]), I(case["cones"][1])
        s = clamp(div(sub(c, outer), add_all([sub(inner, outer), lit(Q("1e-7"))])), 0, 1)
        comes = chain([comes, chain([s, s])])
    return ldir, comes


def fs_hair(case):
    """fs_hair's output (r, g, b) intervals."""
    d = case["d"]
    along = [near(2 * Q(x), 2 * abs(Q(x))) for x in d]
    inv = L.inverse_sqrt(dot(along, along))
    t = [rnd(_mul(x, inv)) for x in along]
    place = [I(-2, 2), I(-2, 2), I(-8, 8)]
    e = normalize([sub([I(0), I(0), I(Q(2) ** 40)][k], place[k]) for k in range(3)])
    lighter = own(case)
    color = [chain([rnd(widen(I(Q(x)), 4 * ulp32(Q(x)))), lighter]) if x else I(0) for x in case["color"]]
    out = [[] for _ in range(3)]
    if case["ambient"]:
        for k in range(3):
            tex = near(case["irradiance"][k], case["irradiance"][k])
            out[k].append(chain([color[k], add_all([tex] * 4), I(Q(1, 4)), I(case["ambient"])]))
        if case["fiber"]:
            cos_e = dot(t, e)
            got = fiber_sky(case, cos_e, sqrt0(sub(I(1), rnd(sq(cos_e)))), color,
                            [near(x, x) for x in case["irradiance"]])
            rest = sub(I(1), I(case["shine"]))
            for k in range(3):
                out[k] = [plus(prod(out[k][0], rest), prod(I(case["shine"]), I(case["ambient"]), got[k]))]
    for second in (False, True)[:1 + bool(case["second"])] if case["intensity"] else ():
        case = light_of(case, place, second)
        ldir, comes = reaching(case, place)
        cos_e, cos_l = dot(t, e), dot(t, ldir)
        sin_e, sin_l = (sqrt0(sub(I(1), rnd(sq(c)))) for c in (cos_e, cos_l))
        m = clamp(sub(rnd(_mul(sin_l, sin_e)), rnd(_mul(cos_l, cos_e))), 0, 1)
        pw = pow0(m, I(case["hardness"]))
        fade = I(1)
        if case["behind"] and case["kind"] == 0:
            behind = sub(near(Q(1, 2), Q(1, 2)), near(Q(1, 2) - Q(case["behind"]), Q(1, 2)))
            per = L.length([I(0), I(0), I(Q(case["scale"]))])
            fade = exp_(neg(div(rnd(_mul(I(case["fade"]), behind)), per)))
            fade = div(rnd(widen(_mul(I(9), fade), 9 * (6 + 15) * ulp32(fade.mag()))), I(9))
        for k in range(3):
            diffuse = _maybe(lambda: chain([color[k], sin_l], [lit_pi()]), color[k], sin_l)
            shine = _maybe(lambda: chain([I(case["shine_color"][k]), I(case["shine"]), pw]), pw,
                           I(Q(case["shine_color"][k]) * Q(case["shine"])))
            part = add_all([diffuse, shine])
            if case["fiber"]:
                if k == 0:
                    got = fiber_light(case, cos_l, cos_e, sin_l, sin_e, dot(ldir, e), color)
                part = plus(prod(sub(I(1), I(case["shine"])), diffuse), prod(I(case["shine"]), got[k]))
            out[k].append(_maybe(lambda: chain([part, I(case["light_color"][k]), I(case["intensity"]), comes, fade]),
                                 part, I(Q(case["light_color"][k]) * Q(case["intensity"]) * comes.hi)))
    res = [add_all(o) if o else I(0) for o in out]
    return [I(min(x.lo, HALF), min(x.hi, HALF)) for x in res]


def sq(a):
    """x * x, which is never below 0."""
    lo = Q(0) if a.lo <= 0 <= a.hi else min(a.lo ** 2, a.hi ** 2)
    return I(lo, max(a.lo ** 2, a.hi ** 2))


# ── the light of single fibres ──────────────────────────────────────────────────────────────

TILT_, F0_ = Q(f32(0.035)), Q(f32(0.046520569))


def _k(x):
    return lit(Q(str(x)))


def prod(*xs):
    """A product, rounded at each step."""
    r = xs[0]
    for x in xs[1:]:
        r = rnd(_mul(r, x))
    return r


def plus(*xs):
    return add_all(list(xs))


def back(x):
    """thrown_back."""
    y = sub(I(1), clamp(x, 0, 1))
    return plus(I(F0_), prod(rnd(sub(I(1), I(F0_))), pow0(y, I(5))))


def bell(x, width):
    e = exp_(neg(div(prod(I(Q(1, 2)), sq(x) if x.lo > 0 or x.hi < 0 else rnd(sq(x))), prod(width, width))))
    return div(e, prod(_k("2.5066283"), width))


def aslant(sl, se, cl, ce):
    half = sqrt0(clamp(plus(I(Q(1, 2)), prod(I(Q(1, 2)), plus(prod(cl, ce), prod(sl, se)))), 0, 1))
    bend = div(I(1), plus(div(_k("1.19"), half), prod(_k("0.36"), half)))
    longer = L.inverse_sqrt(sub(I(1), div(sub(I(1), rnd(sq(half))), _k("2.4025"))))
    return half, bend, longer


def left(color, way):
    return [pow0(c, way) for c in color]


def through(a, cp, color):
    half, bend, longer = a
    off = prod(plus(I(1), prod(bend, sub(_k("0.6"), prod(_k("0.8"), cp)))), sqrt0(plus(I(Q(1, 2)), prod(I(Q(1, 2)), cp))))
    o2 = rnd(sq(off))
    f = back(prod(half, sqrt0(sub(I(1), o2))))
    way = prod(sqrt0(sub(I(1), prod(o2, bend, bend))), longer)
    g = sub(I(1), f)
    return [prod(g, g, x) for x in left(color, way)]


def twice(a, color):
    half, bend, longer = a
    f = back(prod(half, I(Q(1, 2))))
    way = prod(I(2), sqrt0(sub(I(1), prod(I(Q(3, 4)), bend, bend))), longer)
    g = sub(I(1), f)
    return [prod(g, g, f, x) for x in left(color, way)]


def fiber_light(case, sl, se, cl, ce, lde, color):
    """hair.wgsl's fiber_light."""
    w = I(case["fiber"])
    a = aslant(sl, se, cl, ce)
    cp = clamp(div(sub(lde, prod(sl, se)), prod(cl, ce)), -1, 1)
    s = plus(sl, se)
    first = prod(bell(plus(s, I(2 * TILT_)), rnd(_mul(I(2), w))), I(Q(1, 4)),
                 sqrt0(plus(I(Q(1, 2)), prod(I(Q(1, 2)), cp))), back(sqrt0(plus(I(Q(1, 2)), prod(I(Q(1, 2)), lde)))))
    thro = prod(bell(sub(s, I(TILT_)), w), exp_(sub(prod(_k("-3.65"), cp), _k("3.98"))))
    sec = prod(bell(sub(s, rnd(I(3 * TILT_))), rnd(_mul(I(4), w))), exp_(sub(prod(I(17), cp), _k("16.78"))))
    tt, trt = through(a, cp, color), twice(a, color)
    return [plus(prod(I(case["shine_color"][k]), first), prod(thro, tt[k]), prod(sec, trt[k])) for k in range(3)]


def fiber_sky(case, se, ce, color, sky):
    """hair.wgsl's fiber_sky under a sky that is the same everywhere."""
    half, bend, longer = aslant(neg(se), se, ce, ce)
    first = plus(I(F0_), prod(rnd(sub(I(1), I(F0_))), exp_(prod(half, sub(prod(_k("0.9"), half), _k("4.6"))))))
    enters = prod(sub(I(1), first), sub(I(1), first))
    way = prod(I(2), sqrt0(sub(I(1), prod(I(Q(3, 4)), bend, bend))), longer)
    tt, trt = left(color, longer), left(color, way)
    return [plus(prod(I(case["shine_color"][k]), first, I(Q(1, 2)), plus(sky[k], sky[k])),
                 prod(enters, tt[k], sky[k]), prod(enters, first, trt[k], sky[k])) for k in range(3)]


def _fibre_formulas(m):
    """The same formulas in the numbers and functions of m (Decimal, or float for fibre_check): R, TT and TRT from one
    direction, and from a white sky."""
    N, exp, root, power = m
    f0, tilt = N(float(F0_)), N(float(TILT_))

    def clip(x):
        return min(max(x, N(0)), N(1))

    def back_(x):
        return f0 + (1 - f0) * (1 - clip(x)) ** 5

    def asl(sl, se, cl, ce):
        h = root(clip(N("0.5") + N("0.5") * (cl * ce + sl * se)))
        return h, 1 / (N("1.19") / h + N("0.36") * h), 1 / root(1 - (1 - h * h) / N("2.4025"))

    def tt_(a, cp, c):
        off = (1 + a[1] * (N("0.6") - N("0.8") * cp)) * root(max(N("0.5") + N("0.5") * cp, N(0)))
        f = back_(a[0] * root(max(1 - off * off, N(0))))
        return (1 - f) ** 2 * power(c, root(max(1 - off * off * a[1] * a[1], N(0))) * a[2])

    def trt_(a, c):
        f = back_(a[0] * N("0.5"))
        return (1 - f) ** 2 * f * power(c, 2 * root(1 - N("0.75") * a[1] * a[1]) * a[2])

    def bell_(x, w):
        return exp(-x * x / (2 * w * w)) / (N("2.5066282746310005024157652848110") * w)

    def lamp(sl, se, cl, ce, lde, c, w):
        a = asl(sl, se, cl, ce)
        cp = min(max((lde - sl * se) / (cl * ce), N(-1)), N(1))
        s = sl + se
        return (bell_(s + 2 * tilt, 2 * w) * N("0.25") * root(N("0.5") + N("0.5") * cp)
                * back_(root(max(N("0.5") + N("0.5") * lde, N(0)))),
                bell_(s - tilt, w) * exp(N("-3.65") * cp - N("3.98")) * tt_(a, cp, c),
                bell_(s - 3 * tilt, 4 * w) * exp(17 * cp - N("16.78")) * trt_(a, c))

    def sky(se, ce, c):
        a = asl(-se, se, ce, ce)
        first = f0 + (1 - f0) * exp(a[0] * (N("0.9") * a[0] - N("4.6")))
        enters = (1 - first) ** 2
        return (first, enters * power(c, a[2]), enters * first * power(c, 2 * root(1 - N("0.75") * a[1] * a[1]) * a[2]))
    return lamp, sky


def _dpow(c, y):
    return (c.ln() * y).exp() if c > 0 else D(0)


LAMP, SKY = _fibre_formulas((D, lambda x: x.exp(), lambda x: x.sqrt(), _dpow))


def fibre_check():
    """What leaves a fibre on all sides together: by its geometry, by the lamp's formulas over all directions around it,
    and by the sky's. The first is Bravais' law: at the inclination θd a section of the fibre bends light as one of
    n′ = √(n² − sin² θd)/cos θd does; Fresnel's equations are those of n."""
    import math
    lamp, sky = _fibre_formulas((float, math.exp, math.sqrt, lambda c, y: c ** y))
    n = 1.55

    def fresnel(ci):
        ct = math.sqrt(1 - (1 - ci * ci) / (n * n))
        return (((ci - n * ct) / (ci + n * ct)) ** 2 + ((n * ci - ct) / (n * ci + ct)) ** 2) / 2
    worst = 0.0
    for td in (0.0, 0.25, 0.5, 0.75, 1.0):
        for c in (1.0, 0.7, 0.4, 0.1):
            s, k = math.sin(td), math.cos(td)
            np, longer = math.sqrt(n * n - s * s) / k, 1 / math.sqrt(1 - (s / n) ** 2)
            real, steps = 0.0, 2000
            for i in range(steps):
                h = (i + 0.5) / steps
                f = fresnel(k * math.sqrt(1 - h * h))
                t = c ** (math.sqrt(1 - (h / np) ** 2) * longer)
                real += (f + (1 - f) ** 2 * t + (1 - f) ** 2 * f * t * t) / steps
            # The lamp opposite the eye, at each angle around: the bells at their tops, whose areas are 1.
            short, turns = 0.0, 720
            for i in range(turns):
                cp = math.cos(2 * math.pi * (i + 0.5) / turns)
                r, tt, trt = lamp(-s, s, k, k, k * k * cp - s * s, c, 1.0)
                tilt = float(TILT_)
                top = [math.exp(-(m * tilt) ** 2 / (2 * w * w)) / (math.sqrt(2 * math.pi) * w)
                       for m, w in ((2, 2.0), (1, 1.0), (3, 4.0))]
                short += (r / top[0] + tt / top[1] + trt / top[2]) * 2 * math.pi / turns
            for what, v in (("lamps all around", short), ("a white sky", sum(sky(s, k, c)))):
                off = abs(v / real - 1) if real > 0.25 else abs(v - real)
                worst = max(worst, off)
                if off > 0.11:
                    yield f"a fibre at {td}, colour {c}: {what} give {v:.3f}, its geometry {real:.3f}"
    yield worst


def _maybe(f, a, b):
    """The chain f where its values are away from 0; where one (a, b >= 0) may be 0, 0 to the largest."""
    if a.lo > 0 and b.lo > 0:
        return f()
    return I(0, a.hi * b.hi * (1 + Q(1, 2 ** 20)))


def exact(case):
    """The light of Kajiya and Kay in real arithmetic, by the angles between the hair, the light and the eye."""
    pi = D("3.14159265358979323846264338327950288419716939937510582097494459230781640628620899")

    def dt(a, b):
        return sum((x * y for x, y in zip(a, b)), D(0))

    def nrm(v):
        s = dt(v, v).sqrt()
        return [x / s for x in v]
    t = nrm([D(x) for x in case["d"]])
    e = [D(0), D(0), D(1)]
    h = D(((case["hair"] * 1376312589) % 2 ** 32) >> 8) / 2 ** 24
    lighter = 1 + D(case["variation"]) * (2 * h - 1)
    out = [c * lighter * D(i) * D(case["ambient"]) for c, i in zip(map(D, case["color"]), case["irradiance"])]
    if case["fiber"]:
        c = dt(t, e)
        w = D(case["shine"])
        for k in range(3):
            r, tt, trt = SKY(c, (1 - c * c).sqrt(), D(case["color"][k]) * lighter)
            out[k] = (1 - w) * out[k] + w * D(case["ambient"]) * D(case["irradiance"][k]) * (
                D(case["shine_color"][k]) * r + tt + trt)
    lamps = [light_of(case, None, False)] + ([light_of(case, None, True)] if case["second"] else [])
    for lamp in lamps:
        out = [min(x + y, D(HALF)) for x, y in zip(out, exact_light(lamp, t, e, lighter, dt, nrm, pi))]
    return out


def exact_light(case, t, e, lighter, dt, nrm, pi):
    """What one light adds."""
    out = []
    comes = D(1)
    if case["kind"] == 0:
        ld = [-x for x in nrm([D(x) for x in case["light"]])]
    else:
        to = [D(x) for x in case["light"]]
        far = dt(to, to).sqrt()
        ld = nrm(to)
        comes = 1 / (far * far + 1)
        if case["range"] > 0:
            comes *= max(1 - (far / D(case["range"])) ** 4, D(0)) ** 2
        if case["kind"] == 2:
            c = -dt(ld, nrm([D(x) for x in case["spot"]]))
            inner, outer = (D(x) for x in case["cones"])
            comes *= min(max((c - outer) / (inner - outer), D(0)), D(1)) ** 2
    # cos of the sum of the two angles, turned round: 1 where they add up to half a turn.
    cl, ce = dt(t, ld), dt(t, e)
    sl, se = (max(1 - c * c, D(0)).sqrt() for c in (cl, ce))
    m = max(sl * se - cl * ce, D(0))
    fade = D(1)
    if case["behind"] and case["kind"] == 0:
        fade = (-D(case["fade"]) * D(case["behind"]) / D(case["scale"])).exp()
    for k in range(3):
        c = D(case["color"][k]) * lighter
        shine = D(case["shine_color"][k]) * D(case["shine"]) * (m ** D(case["hardness"]) if m > 0 else D(0))
        if case["fiber"]:
            r, tt, trt = LAMP(cl, ce, sl, se, dt(ld, e), c, D(case["fiber"]))
            w = D(case["shine"])
            shine = w * (D(case["shine_color"][k]) * r + tt + trt) - w * c / pi * sl
        out.append((c / pi * sl + shine) * D(case["light_color"][k]) * D(case["intensity"]) * comes * fade)
    return out


def _c(name, span=8, **kw):
    c = dict(name=name, span=span, d=[4.0, 0.0, 0.0], color=[0.8, 0.5, 0.3], variation=0.0, fade=0.0,
             shine_color=[1.0, 0.75, 0.5], shine=0.0, hardness=60.0, kind=0, light=[0.0, 0.0, -1.0], spot=[0.0, 0.0, -1.0],
             range=0.0, cones=[0.0, 0.0], light_color=[1.0, 0.5, 0.75], intensity=0.0, ambient=0.0,
             irradiance=[0.0] * 3, hair=0, behind=0.0, scale=0.0625, second=[], fiber=0.0)
    c.update(kw)
    for k, v in c.items():
        if k in ("name", "span", "kind", "hair"):
            continue
        c[k] = [f32(x) for x in v] if isinstance(v, (list, tuple)) else f32(v)
    return c


TILT = dict(d=[3.0, 0.0, 4.0])                      # (0.6, 0, 0.8): cos to the eye 0.8
# The light that leaves this hair to the eye where it is brightest comes in at cos −0.8: here (−0.8) t + 0.6 (y).
PEAK = dict(light=[0.48, -0.6, 0.64])
CASES = [
    _c("straight across the light: a surface that faces it", intensity=3.0),
    _c("at 41 degrees to it", d=[3.0, 1.0, 2.0], light=[-0.5, -0.25, -1.0], intensity=3.0),
    # A cosine near 1 is known to some 2^-19, and 60 times the logarithm of it is raised.
    _c("the shine where the angles add up to 180 degrees", color=[0.0, 0.0, 0.0], shine=0.5, intensity=4.0, **TILT, **PEAK),
    _c("beside its peak, with the colour", shine=0.5, hardness=20.0, intensity=4.0, light=[0.2, -0.6, 0.7], **TILT),
    _c("the same hair from its end to its root", shine=0.5, hardness=20.0, intensity=4.0, light=[0.2, -0.6, 0.7],
       d=[-3.0, 0.0, -4.0]),
    # sin(t, l) is the root of what is left of 1 - cos^2, some 2^-22: up to 2^-10 or so, where it should be 0.
    _c("it points at the light: no colour, and no shine", shine=0.5, intensity=1.0, light=[-3.0, 0.0, -4.0], span=1e9, **TILT),
    _c("light from all sides alone", ambient=0.5, irradiance=[0.5, 1.0, 0.75], **TILT),
    _c("the sixth hair, and all of it together", variation=0.4, hair=5, shine=0.25, hardness=30.0, intensity=2.0,
       light=[0.3, -0.5, 0.3], ambient=0.25, irradiance=[0.25, 0.5, 1.0], **TILT),
    _c("two metres behind the first thing in the light's way, fading to 1/e in one", intensity=3.0, fade=1.0, behind=0.125),
    _c("the same, fading in half a metre", intensity=3.0, fade=2.0, behind=0.125),
    _c("the same map, 40 metres deep: five metres behind", intensity=3.0, fade=0.25, behind=0.125, scale=0.025),
    _c("in the shadow of the first light, and lit by a second", intensity=3.0, fade=2.0, behind=0.125,
       second=[0.0, -0.6, -0.8, 0.25, 1.0, 0.5, 2.0]),
    _c("a point light comes first: the map isn't for it", kind=1, light=[0.0, 0.6 * FAR, 0.8 * FAR],
       intensity=4.0 * FAR ** 2, fade=2.0, behind=0.125),
    _c("a point light", kind=1, light=[0.0, 0.6 * FAR, 0.8 * FAR], intensity=4.0 * FAR ** 2),
    _c("a point light half as far as it reaches", kind=1, light=[0.0, 0.6 * FAR, 0.8 * FAR], range=2.0 * FAR,
       intensity=4.0 * FAR ** 2),
    _c("a spot light, between its two cones", kind=2, light=[0.0, 0.6 * FAR, 0.8 * FAR], spot=[0.0, -0.8, -0.6],
       cones=[0.98, 0.9], intensity=4.0 * FAR ** 2),
    # Single fibres. The eye is 53 degrees up the hair in the tilted ones, so what comes in at 53 down it is sent there.
    _c("a fibre lit from the eye's side: the two shines", 40, fiber=0.125, shine=1.0, intensity=20.0, light=[0.1, 0.05, -1.0]),
    _c("lit from behind: what goes through it", 40, fiber=0.125, shine=1.0, intensity=4.0, light=[0.05, 0.1, 1.0]),
    _c("from the side", 60, fiber=0.125, shine=1.0, intensity=20.0, light=[0.05, -1.0, 0.1]),
    _c("a tilted one, lit where the first shine is", 60, fiber=0.15, shine=1.0, intensity=40.0, light=[1.0, 0.05, 0.02],
       **TILT),
    _c("and the same hair from its end to its root: another shine", 60, fiber=0.15, shine=1.0, intensity=40.0,
       light=[1.0, 0.05, 0.02], d=[-3.0, 0.0, -4.0]),
    _c("half as single fibres and half as Kajiya and Kay's colour, twice as wide", 40, fiber=0.25, shine=0.5, intensity=8.0,
       light=[0.1, -0.7, -0.6]),
    _c("fibres under a sky alone", 40, fiber=0.125, shine=1.0, ambient=0.5, irradiance=[0.5, 1.0, 0.75]),
    _c("tilted, a sky and a lamp, the third hair", 60, fiber=0.125, shine=0.75, ambient=0.5, irradiance=[1.0, 0.5, 0.75],
       variation=0.25, hair=2, intensity=8.0, light=[0.8, 0.3, 0.3], **TILT),
]


def stored(o):
    return [(L.f16_down(c.lo), L.f16_up(c.hi)) for c in o]


def derive():
    rows, problems = [], []
    for k, c in enumerate(CASES):
        acc, ex = stored(fs_hair(c)), exact(c)
        for ch, ((lo, hi), e) in enumerate(zip(acc, ex)):
            if not lo <= Q(e) <= hi:
                problems.append(f"case {k} ({c['name']}) channel {ch}: exact {float(e)} outside [{float(lo)}, {float(hi)}]")
            if (hi - lo) / L.ulp16(hi) > c["span"]:
                problems.append(f"case {k} ({c['name']}) channel {ch}: {float((hi - lo) / L.ulp16(hi)):.1f} f16 wide")
        rows.append((c, acc, ex))
    # What the shader must tell apart; and what is the same: a hair turned round.
    for a, b in ((0, 1), (2, 3), (0, 8), (8, 9), (8, 10), (9, 11), (13, 14), (13, 15), (3, 7)):
        if all(rows[a][1][ch][0] <= rows[b][1][ch][1] and rows[b][1][ch][0] <= rows[a][1][ch][1] for ch in range(3)):
            problems.append(f"cases {a} and {b} can't be told apart")
    if rows[12][1] != rows[13][1]:
        problems.append("a point light in a shadow that isn't its own has another range")
    if rows[3][1] != rows[4][1]:
        problems.append("a hair turned round has another range")
    if max(rows[5][1][ch][1] for ch in range(3)) > Q(1, 400):
        problems.append("a hair that points at the light may be bright")
    for a, b in ((16, 17), (16, 18), (19, 20), (17, 21), (22, 6)):
        if all(rows[a][1][ch][0] <= rows[b][1][ch][1] and rows[b][1][ch][0] <= rows[a][1][ch][1] for ch in range(3)):
            problems.append(f"cases {a} and {b} can't be told apart")
    *off, worst = fibre_check()
    problems += off
    print(f"gen_hair: single fibres within {worst:.0%} of their geometry")
    # The peak is the peak: any other light of the same strength gives this hair less shine.
    for dl in ([0.02, 0, 0], [0, 0.02, 0], [0, 0, 0.02], [-0.02, 0, 0], [0, -0.02, 0], [0, 0, -0.02]):
        c = dict(CASES[2], light=[x + y for x, y in zip(CASES[2]["light"], dl)])
        if exact(c)[0] > rows[2][2][0]:
            problems.append(f"a light turned by {dl} gives more shine than the peak")
    return rows, problems


def words(c, acc):
    b = L.bits32
    w = [b(x) for x in c["d"]]
    w += [b(x) for x in c["color"]] + [b(c["variation"])] + [b(x) for x in c["color"]] + [b(c["fade"])]
    w += [b(x) for x in c["shine_color"]] + [b(c["shine"]), b(c["hardness"])]
    w += [b(x) for x in c["light"]] + [b(float(c["kind"]))] + [b(x) for x in c["spot"]] + [b(c["range"])]
    w += [b(x) for x in c["light_color"]] + [b(c["intensity"])] + [b(x) for x in c["cones"]] + [0, 0]
    w += [b(1.0 if c["intensity"] else 0.0), b(c["ambient"])] + [L.f16_bits(Q(x)) for x in c["irradiance"]]
    w += [c["hair"], b(c["behind"])]
    for lo, hi in acc:
        w += [L.f16_bits(lo), L.f16_bits(hi)]
    w += [b(x) for x in c["second"] or [0.0] * 7] + [b(c["scale"])]
    w[32] = b(float(bool(c["intensity"]) + bool(c["second"])))
    return w + [b(c["fiber"]), 0]


def render(rows):
    out = ["# hair_cases.cyr — generated by scripts/oracle/gen_hair.py; do not edit (regenerate: python3 -I -B",
           "# scripts/oracle/gen_hair.py .). Each lit case of tests/gpu_hair.cyr: its inputs and the f16 values (bits,",
           "# inclusive) each channel may hold, derived from Kajiya and Kay's light, or that of single fibres, and WGSL's",
           "# rules (see the script's docstring).", "", "# The number of cases.", "fn hac_count(): i64 {", f"    return {len(rows)};", "}", "",
           "# Case k into out, 55 words: 0 half the hair (3 f32, bits); 3 the 13 f32 of its SrHairLook; 16 the light's 16 f32",
           "# (an SrGpuLight); 32 how many lights and 33 the ambient intensity (f32 bits); 34 the irradiance (3 f16 bits);",
           "# 37 the hair's number; 38 how much nearer to the light another hair is (f32 bits, 0 for none); 39 the f16",
           "# ranges (lo, hi) of r, g and b; 45 a second directional light's direction, colour and intensity (7 f32, bits;",
           "# all 0 for none); 52 how much deeper the shadow map's light has a metre (f32 bits); 53 the look's fiber.", "fn hac_case(k, out) {"]
    for k, (c, acc, ex) in enumerate(rows):
        out.append(f"    {'if' if k == 0 else 'elif'} (k == {k}) {{")
        out.append(f"        # {c['name']}")
        out.append("        # exact: " + ", ".join(f"{float(e):.8g}" for e in ex))
        w = words(c, acc)
        assert len(w) == 55, len(w)
        for i in range(0, 55, 5):
            out.append(f"        _hac_put5(out + {8 * i}, " + ", ".join(f"0x{x:X}" for x in w[i:i + 5]) + ");")
        out.append("    }" if k == len(rows) - 1 else "    }")
    s = "\n".join(out).replace("    }\n    elif", "    } elif")
    s += "\n    return out;\n}\n\n# Five words at p.\nfn _hac_put5(p, a, b, c, d, e) {\n"
    s += "".join(f"    store64(p + {8 * i}, {n});\n" for i, n in enumerate("abcde")) + "    return p;\n}\n"
    return s


def main():
    rows, problems = derive()
    for p in problems:
        print("gen_hair:", p)
    if problems:
        return 1
    text = render(rows)
    if CHECK:
        try:
            with open(OUT, encoding="utf-8") as f:
                ok = f.read() == text
        except FileNotFoundError:
            ok = False
        if not ok:
            print("tests/hair_cases.cyr: stale (run scripts/oracle/gen_hair.py . to regenerate)")
            return 1
    else:
        with open(OUT, "w", encoding="utf-8") as f:
            f.write(text)
        print("wrote tests/hair_cases.cyr")
    wide = max((hi - lo) / L.ulp16(hi) for c, acc, _ in rows if c["span"] < 1e6 for lo, hi in acc)
    print(f"gen_hair: ok ({len(rows)} cases; at most {float(wide):.0f} f16 wide)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
