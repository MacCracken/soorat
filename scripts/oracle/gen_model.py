#!/usr/bin/env python3
"""Class G for the model pipeline (ADR 0003 #7, ADR 0002 #90): the f16 values a conforming device may write for each lit
case of tests/gpu_model_pipeline.cyr, derived from shaders/model.wgsl, never measured. Writes tests/model_cases.cyr.

    python3 -I -B scripts/oracle/gen_model.py .           # write tests/model_cases.cyr
    python3 -I -B scripts/oracle/gen_model.py . --check   # exit 1 if it is stale or a self-check fails

**The scene** is gen_lit.py's, and so are the rules (its docstring; its interval arithmetic is imported): a quad over the
whole 16 x 16 rgba16float target at z 1/2, view_proj and model the identity, camera_pos (0, 0, 2^40), one directional
light, a shadow projection of zeros (always lit), the target cleared to (0, 0, 0, 0). What a case adds:
- **Five 1 x 1 pictures**, sampled nearest. A linear texel's byte c is c/255 within the filtering allowance, 2^-20 of it.
  The sRGB pictures' colour bytes are 0 or 255, which decode to exactly 0 and 1 (how precisely others decode isn't
  bounded: the corpus `sprite_grid`'s open question); their alpha is linear.
- **Image-based light**: uniform HDR cubes and a uniform 1 x 1 LUT of bytes 0 and 255, so that no lookup depends on
  where it reads.
- **Derivatives** (the normal picture's directions). WGSL gives dpdx and dpdy no accuracy, but says what they are:
  differences between neighbouring fragments of the interpolated value. Each interpolated component is within 2^-20 of
  its largest magnitude (the one stated assumption, ADR 0003 #7), so a difference is within 2^-19 of it. The position
  and the texture coordinates are linear on the quad, so their differences are the same at every pixel: 1/8 in x and y,
  1/16 in u and v.
- **From behind**: the quad wound the other way and drawn two-sided, so front_facing is false.
- **A joint**: the vertex stage's `bend` with one joint of weight 1, whose matrix leaves the positions where they are
  and changes the normal.
- **A normal picture in BC5** (2.5.0; ADR 0002 #103), x and y alone: z is √(1 − x² − y²) before the picture's strength
  counts, as it would stand in the picture. tests/data/ktx2/slope-bc5.ktx2 is one direction all over, whose blocks have
  each channel's one byte at both ends, so that no card has anything to interpolate.
- **The domes** (tests/gpu_ktx2.cyr): one half ball as a BC5 and as a BC7 file (tests/data/ktx2/), 16 x 16 texels on the
  16 x 16 pixels, nearest. Each texel is expected.txt's, give or take what cards differ by (CARD).
Each case's range must hold the exact value at the quad's centre, and be at most 8 f16 wide unless it says why. Stdlib
only.
"""
import os
import sys
from decimal import Decimal as D
from fractions import Fraction as Q

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gen_lit as L  # noqa: E402  (its argv handling reads the same root)
from gen_lit import I, DELTA, add_all, chain, clamp, div, dot, lit, lit_pi, mix, neg, normalize, pow_, rnd, sub, vmax  # noqa: E402
from gen_lit import _mul, widen  # noqa: E402

ROOT, CHECK = L.ROOT, L.CHECK
OUT = os.path.join(ROOT, "tests", "model_cases.cyr")
f32 = L.f32
HALF = 65504                              # the largest finite f16
KTX2 = os.path.join(ROOT, "tests", "data", "ktx2", "expected.txt")
# How many of 255 steps a card's texel may lie from expected.txt's, by VkFormat: the specification leaves the values in
# between a BC5 block's two ends open; BC7's are exact (one step for what the sampler does to it).
CARD = {141: 2, 145: 1}


def cross(a, b):
    """Inherited from (a.y*b.z - a.z*b.y, ...)."""
    return [sub(rnd(_mul(a[(i + 1) % 3], b[(i + 2) % 3])), rnd(_mul(a[(i + 2) % 3], b[(i + 1) % 3]))) for i in range(3)]


def texel(b, off=0):
    """A sampled channel of byte b, which the card may have `off` steps higher or lower."""
    return widen(I(Q(max(b - off, 0), 255), Q(min(b + off, 255), 255)), DELTA * Q(min(b + off, 255), 255))


def around(x, mag):
    """A derivative whose exact value is x, of an interpolated value at most mag: a difference of two such values."""
    return rnd(widen(I(Q(x)), 2 * DELTA * Q(mag)))


def vertex_normal(case):
    """The world normal of every vertex: bend's, when there is a joint, then `placed`'s with identity rows."""
    n = [I(c) for c in case["normal"]]
    j = case.get("joint")
    if j:
        a, b, c = ([I(j[4 * k + r]) for r in range(3)] for k in range(3))       # w 1: m = joint exactly
        bc, ca, ab = cross(b, c), cross(c, a), cross(a, b)
        n = [add_all([rnd(_mul(bc[k], n[0])), rnd(_mul(ca[k], n[1])), rnd(_mul(ab[k], n[2]))]) for k in range(3)]
        d = dot(a, bc)
        assert d.lo > 0 or d.hi < 0
        if d.hi < 0:
            n = [neg(x) for x in n]
        n = normalize(n)
    return normalize(n)


def turned(case, ng):
    """The shader's `turned`: ng, or ng with the normal picture."""
    s = I(case["normal_scale"]) if case["pictures"]["normal"] else I(0)
    if s.zero():
        return ng
    mir = -1 if case.get("mirror_u") else 1
    dpx = [around(Q(1, 8), 1), around(0, 1), around(0, Q(1, 2))]
    dpy = [around(0, 1), around(Q(-1, 8), 1), around(0, Q(1, 2))]
    dux = [around(Q(mir, 16), 1), around(0, 1)]
    duy = [around(0, 1), around(Q(1, 16), 1)]
    det = sub(rnd(_mul(dux[0], duy[1])), rnd(_mul(duy[0], dux[1])))
    assert det.lo > 0 or det.hi < 0, det
    sg = I(1 if det.lo > 0 else -1)
    along = [rnd(_mul(sg, sub(rnd(_mul(dpx[k], duy[1])), rnd(_mul(dpy[k], dux[1]))))) for k in range(3)]
    up = [rnd(_mul(sg, sub(rnd(_mul(dpx[k], duy[0])), rnd(_mul(dpy[k], dux[0]))))) for k in range(3)]
    dn = dot(ng, along)
    flat = [sub(along[k], rnd(_mul(ng[k], dn))) for k in range(3)]
    inv = L.inverse_sqrt(dot(flat, flat))
    t = [rnd(_mul(x, inv)) for x in flat]
    b = cross(ng, t)
    way = dot(b, up)
    assert way.lo > 0 or way.hi < 0, way
    if way.hi < 0:
        b = [neg(x) for x in b]
    tx = [texel(c, case.get("off", 0)) for c in case["pictures"]["normal"]]
    m = [sub(rnd(_mul(x, I(2))), I(1)) for x in tx]
    if case.get("xy"):
        left = sub(I(1), dot(m[:2], m[:2]))
        assert left.lo > 0, left                                             # so max(left, 0) is left
        m[2] = L.sqrt(left)
    m = [rnd(_mul(m[0], s)), rnd(_mul(m[1], s)), m[2]]
    return normalize([add_all([rnd(_mul(t[k], m[0])), rnd(_mul(b[k], m[1])), rnd(_mul(ng[k], m[2]))]) for k in range(3)])


def fs_model(case):
    """fs_main's output (r, g, b, a) intervals."""
    pics = case["pictures"]
    colour = L.interpolated([I(1)] * 4)
    base_t = [texel(c) for c in (pics["base"] or [255] * 4)]
    base = [chain([base_t[k], colour[k], I(case["factor"][k])]) for k in range(4)]
    albedo = base[:3]
    mr = [texel(c) for c in (pics["rough"] or [255] * 4)]
    m = rnd(_mul(I(case["metallic"]), mr[2]))
    rough = vmax(rnd(_mul(I(case["roughness"]), mr[1])), lit(Q("0.04")))
    n = turned(case, normalize(L.interpolated(vertex_normal(case))))
    if case.get("back"):
        n = [neg(x) for x in n]
    p_in = [widen(I(-1, 1), 2 * DELTA), widen(I(-1, 1), 2 * DELTA), widen(I(Q(1, 2)), DELTA)]
    v = normalize([sub([I(0), I(0), I(Q(2) ** 40)][k], p_in[k]) for k in range(3)])
    n_dot_v = vmax(dot(n, v), lit(Q("0.001")))
    f0 = [mix(lit(Q("0.04")), albedo[k], m) for k in range(3)]
    # The image-based light: (diffuse + specular) * ambient.a * open.
    amb = I(case["ambient"])
    one_m = sub(I(1), m)
    ambient = [I(0)] * 3
    if not amb.zero():
        assert n_dot_v.hi < 1, n_dot_v
        pw = pow_(sub(I(1), clamp(n_dot_v, 0, 1)), I(5))
        reach = [vmax(sub(I(1), rough), f0[k]) for k in range(3)]
        k_s = [add_all([f0[k], rnd(_mul(sub(reach[k], f0[k]), pw))]) for k in range(3)]
        lx, ly = (I(Q(b, 255)) for b in case["lut"])
        irr = [widen(I(Q(x)), DELTA * Q(x)) for x in case["irradiance"]]
        pre = [widen(I(Q(x)), DELTA * Q(x)) for x in case["prefiltered"]]
        occ = texel(pics["occlusion"][0]) if pics["occlusion"] else texel(255)
        open_ = add_all([I(1), rnd(_mul(I(case["occlusion_strength"]), sub(occ, I(1))))])
        for k in range(3):
            diffuse = chain([sub(I(1), k_s[k]), one_m, albedo[k], irr[k]])
            specular = chain([pre[k], add_all([rnd(_mul(k_s[k], lx)), ly])])
            ambient[k] = chain([add_all([diffuse, specular]), amb, open_])
    # The light: compute_light_contribution, directional, times sample_shadow's 1.
    direct = [I(0)] * 3
    if case["intensity"] != 0:
        ldir = [neg(x) for x in normalize([I(x) for x in case["light_dir"]])]
        h = normalize([add_all([v[k], ldir[k]]) for k in range(3)])
        n_dot_l, n_dot_h, h_dot_v = vmax(dot(n, ldir), I(0)), vmax(dot(n, h), I(0)), vmax(dot(h, v), I(0))
        assert n_dot_l.lo > 0 and h_dot_v.hi < 1, (case["name"], n_dot_l, h_dot_v)
        a = chain([rough, rough])
        a2 = chain([a, a])
        ndh = clamp(n_dot_h, 0, 1)
        denom = add_all([chain([ndh, ndh, sub(a2, I(1))]), I(1)])
        denom = vmax(denom, I(a2.lo * (1 - Q(1, 2 ** 20)) - Q(1, 2 ** 22)))    # ndh <= 1, so 1 - ndh^2(1 - a2) >= a2
        d = div(a2, chain([lit_pi(), denom, denom]))
        pwl = pow_(sub(I(1), clamp(h_dot_v, 0, 1)), I(5))
        f = [add_all([f0[k], rnd(_mul(sub(I(1), f0[k]), pwl))]) for k in range(3)]
        rr = add_all([rough, I(1)])
        kk = chain([rr, rr], [I(8)])

        def ggx(x):
            nd = clamp(x, 0, 1)
            return div(nd, add_all([chain([nd, sub(I(1), kk)]), kk, lit(Q("1e-7"))]))
        g = chain([ggx(n_dot_v), ggx(n_dot_l)])
        den = vmax(chain([I(4), n_dot_v, n_dot_l]), lit(Q("0.001")))
        for k in range(3):
            spec = chain([d, g, f[k]], [den])
            diff = chain([sub(I(1), f[k]), one_m, albedo[k]], [lit_pi()])
            direct[k] = chain([add_all([diff, spec]), I(case["light_color"][k]), I(case["intensity"]), n_dot_l])
    em = [texel(c) for c in (pics["emissive"] or [255] * 4)]
    glow = [rnd(_mul(I(case["emissive"][k]), em[k])) for k in range(3)]
    out = [add_all([ambient[k], direct[k], glow[k]]) for k in range(3)]
    out = [I(min(x.lo, HALF), min(x.hi, HALF)) for x in out]                # min(colour, LARGEST_HALF)
    return out + [base[3] if case["alpha_mode"] == 2 else I(1)]


def stored(o):
    """gen_lit's `stored`; under alpha 1 exactly the blend is 1·x = x (Vulkan), with no rounding of its own."""
    if o[3].lo == o[3].hi == 1:
        return [(L.f16_down(c.lo), L.f16_up(c.hi)) for c in o]
    return L.stored(o)


def exact(case):
    """The same formula in exact real arithmetic (80 digits) at p = (0, 0, 1/2)."""
    pi = D("3.14159265358979323846264338327950288419716939937510582097494459230781640628620899")
    pics = case["pictures"]

    def by(p, k):
        return D(p[k]) / 255 if p else D(1)

    def dt(a, b):
        return sum((x * y for x, y in zip(a, b)), D(0))

    def nrm(v):
        s = dt(v, v).sqrt()
        return [x / s for x in v]

    def crs(a, b):
        return [a[(i + 1) % 3] * b[(i + 2) % 3] - a[(i + 2) % 3] * b[(i + 1) % 3] for i in range(3)]
    n = [D(x) for x in case["normal"]]
    j = case.get("joint")
    if j:
        # The inverse transpose of the joint's 3 x 3, by solving M^T n' = n (Cramer).
        a, b, c = ([D(j[4 * k + r]) for r in range(3)] for k in range(3))
        det = dt(a, crs(b, c))
        n = [(crs(b, c)[k] * n[0] + crs(c, a)[k] * n[1] + crs(a, b)[k] * n[2]) / det for k in range(3)]
    n = nrm(n)
    if pics["normal"]:
        # u grows with +x (or -x), v with -y: x along u, y the other way of v (glTF 2.0 3.9.3), both on the surface.
        t = [D(-1 if case.get("mirror_u") else 1), D(0), D(0)]
        t = nrm([t[k] - n[k] * dt(n, t) for k in range(3)])
        b = crs(n, t)
        if b[1] < 0:
            b = [-x for x in b]
        s = D(case["normal_scale"])
        mm = [2 * by(pics["normal"], k) - 1 for k in range(3)]
        if case.get("xy"):
            mm[2] = (1 - mm[0] ** 2 - mm[1] ** 2).sqrt()
        mm = [mm[0] * s, mm[1] * s, mm[2]]
        n = nrm([t[k] * mm[0] + b[k] * mm[1] + n[k] * mm[2] for k in range(3)])
    if case.get("back"):
        n = [-x for x in n]
    v = [D(0), D(0), D(1)]
    base = [by(pics["base"], k) * D(case["factor"][k]) for k in range(4)]
    m = D(case["metallic"]) * by(pics["rough"], 2)
    rough = max(D(case["roughness"]) * by(pics["rough"], 1), D("0.04"))
    ndv = max(dt(n, v), D("0.001"))
    out = []
    for k in range(3):
        f0 = D("0.04") * (1 - m) + base[k] * m
        x = D(case["emissive"][k]) * by(pics["emissive"], k)
        if case["ambient"]:
            ks = f0 + (max(1 - rough, f0) - f0) * (1 - ndv) ** 5
            lx, ly = (D(c) / 255 for c in case["lut"])
            op = 1 + D(case["occlusion_strength"]) * (by(pics["occlusion"], 0) - 1)
            x += ((1 - ks) * (1 - m) * base[k] * D(case["irradiance"][k]) + D(case["prefiltered"][k]) * (ks * lx + ly)) \
                * D(case["ambient"]) * op
        if case["intensity"]:
            ld = [-y for y in nrm([D(y) for y in case["light_dir"]])]
            h = nrm([v[i] + ld[i] for i in range(3)])
            ndl, ndh, hdv = max(dt(n, ld), D(0)), max(dt(n, h), D(0)), max(dt(h, v), D(0))
            a2 = rough ** 4
            dn = ndh * ndh * (a2 - 1) + 1
            kk = (rough + 1) ** 2 / 8

            def ggx(y):
                return y / (y * (1 - kk) + kk + D("1e-7"))
            f = f0 + (1 - f0) * (1 - hdv) ** 5
            sp = a2 / (pi * dn * dn) * ggx(ndv) * ggx(ndl) * f / max(4 * ndv * ndl, D("0.001"))
            x += ((1 - f) * (1 - m) * base[k] / pi + sp) * D(case["light_color"][k]) * D(case["intensity"]) * ndl
        out.append(min(x, D(HALF)))
    return out + [base[3] if case["alpha_mode"] == 2 else D(1)]


NONE = {"base": None, "rough": None, "normal": None, "occlusion": None, "emissive": None}
LIT = dict(light_dir=[-0.3, -0.5, -1.0], light_color=[1.0, 1.0, 1.0], intensity=2.0)
ALL = dict(ambient=0.5, irradiance=[0.5, 1.0, 0.75], prefiltered=[1.5, 0.75, 2.0], lut=[255, 0])


def _c(name, pictures=None, span=8, **kw):
    c = dict(name=name, span=span, pictures=dict(NONE, **(pictures or {})), metallic=0.0, roughness=0.5,
             factor=[0.8, 0.6, 0.4, 1.0], normal=[0.0, 0.6, 0.8], normal_scale=1.0, occlusion_strength=1.0,
             emissive=[0.0, 0.0, 0.0], alpha_mode=0, light_dir=[0.0, 0.0, -1.0], light_color=[1.0, 1.0, 1.0],
             intensity=0.0, ambient=0.0, irradiance=[0.0] * 3, prefiltered=[0.0] * 3, lut=[0, 0])
    c.update(kw)
    for k, v in c.items():
        if k in ("name", "span", "pictures", "alpha_mode", "lut", "back", "mirror_u", "cw", "xy", "off"):
            continue
        c[k] = [f32(x) for x in v] if isinstance(v, (list, tuple)) else f32(v)
    return c


CASES = [
    _c("no pictures: a light alone", **LIT),
    _c("the metalness and roughness picture: roughness green, metalness blue", {"rough": [10, 180, 90, 255]},
       metallic=0.9, roughness=0.8, **LIT),
    _c("the normal picture, x along u and y against v", {"normal": [180, 90, 220, 255]}, normal=[0.1, 0.2, 0.9], **LIT),
    _c("the same, u running the other way", {"normal": [180, 90, 220, 255]}, normal=[0.1, 0.2, 0.9], mirror_u=1, **LIT),
    _c("the same, half as strong", {"normal": [180, 90, 220, 255]}, normal=[0.1, 0.2, 0.9], normal_scale=0.5, **LIT),
    _c("light from all sides, no pictures", **ALL),
    _c("the same, less what the occlusion picture keeps out", {"occlusion": [100, 0, 0, 255]}, occlusion_strength=0.7,
       **ALL),
    _c("emission: a factor through its picture", {"emissive": [255, 0, 255, 255]}, emissive=[0.75, 0.5, 0.3]),
    _c("all five, blended by the base colour picture's alpha",
       {"base": [255, 0, 255, 128], "rough": [0, 200, 60, 255], "normal": [100, 160, 230, 255],
        "occlusion": [150, 9, 9, 255], "emissive": [0, 255, 255, 255]},
       metallic=1.0, roughness=0.9, normal=[0.1, 0.2, 0.9], normal_scale=0.8, occlusion_strength=0.5,
       emissive=[0.5, 0.125, 0.25], alpha_mode=2, factor=[0.8, 0.6, 0.4, 0.75], **LIT, **ALL),
    _c("from behind, two-sided: the normal the other way", normal=[0.0, -0.6, -0.8], back=1, **LIT),
    _c("from behind with a normal picture: the mapped normal the other way", {"normal": [180, 90, 220, 255]},
       normal=[-0.1, -0.2, -0.9], back=1, **LIT),
    # The width: at the highlight's peak 1 - ndh^2(1 - a2) cancels to a2 = 10^-4, and n.h is known to some 2^-19.
    # pbr.wgsl's 1e-7 beside pi*a2^2 would make it 4.2 times too dark, far outside.
    _c("the peak of a smooth surface's highlight", roughness=0.1, factor=[0.0, 0.0, 0.0, 1.0], normal=[0.0, 0.25, 1.0],
       light_dir=[0.0, -0.5, -0.9375], light_color=[1.0, 1.0, 1.0], intensity=0.5, span=400),
    # Roughness 0 (0.04) and all metal: the peak is some 31,000 times the light, past what an f16 holds, so the shader's
    # own limit is what arrives, exactly.
    _c("the peak of a mirror's highlight, held at the largest f16", metallic=1.0, roughness=0.0,
       factor=[1.0, 1.0, 1.0, 1.0], normal=[0.0, 0.25, 1.0], light_dir=[0.0, -0.5, -0.9375], intensity=1000.0, span=0),
    _c("bent by a joint that stretches 4 times along z: the normal leans the other way",
       joint=[1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 4, 0, 0, 0, -1.5, 1], **LIT),
    _c("bent by a joint that mirrors z: its front, wound and facing the other way, comes round", cw=1, joint=[1, 0, 0, 0, 0, 1, 0, 0, 0, 0, -4, 0, 0, 0, 2.5, 1],
       normal=[0.0, 0.6, -0.8], **LIT),
    _c("a normal picture in BC5, x and y alone: z from these two", {"normal": [204, 128, 0, 255]}, xy=1,
       normal=[0.1, 0.2, 0.9], **LIT),
    _c("the same, half as strong: z stays what it was", {"normal": [204, 128, 0, 255]}, xy=1, normal=[0.1, 0.2, 0.9],
       normal_scale=0.5, **LIT),
]


def picture(name):
    """tests/data/ktx2/expected.txt's level 0 of a file: its VkFormat and its texels, row by row."""
    with open(KTX2, encoding="ascii") as f:
        lines = f.read().split("\n")
    at = next(i for i, line in enumerate(lines) if line.startswith(name + " "))
    vk, _, h = (int(x) for x in lines[at].split()[1:4])
    return vk, [list(bytes.fromhex(t)) for line in lines[at + 2:at + 2 + h] for t in line.split()]


# What both domes are drawn with: a rough white surface, and a light from the upper right that reaches all of a dome.
DOME = dict(roughness=1.0, factor=[1.0, 1.0, 1.0, 1.0], normal=[0.0, 0.0, 1.0], light_dir=[-0.2, -0.3, -1.0], intensity=2.0)


def domes():
    """For each pixel the f16 range of its grey in BC5 and in BC7; how far the two exact values are apart; and what is
    wrong. They are that far apart by what hada's blocks lose, BC7's most of all: three channels that go their own ways
    in 16 x 16 texels are the hardest thing for it. A surface that faces away would be 0.3 to 0.6 off."""
    out, problems, apart = [], [], []
    files = [picture("dome-bc5.ktx2"), picture("dome-bc7.ktx2")]
    for k in range(256):
        word, values = [], []
        for vk, texels in files:
            c = _c("dome", {"normal": texels[k]}, xy=vk == 141, off=CARD[vk], **DOME)
            acc, e = stored(fs_model(c))[0], exact(c)[0]
            if not acc[0] <= Q(e) <= acc[1]:
                problems.append(f"dome texel {k} ({vk}): exact {float(e)} outside [{float(acc[0])}, {float(acc[1])}]")
            word += acc
            values.append(e)
        apart.append(abs(values[0] - values[1]))
        out.append(word)
    most, mean = max(apart), sum(apart) / 256
    if most > D("0.06") or mean > D("0.015"):
        problems.append(f"the domes are up to {most:.4f} apart, {mean:.4f} on the average")
    return out, (most, mean), problems


def derive():
    rows, problems = [], []
    for k, c in enumerate(CASES):
        acc, ex = stored(fs_model(c)), exact(c)
        for ch, ((lo, hi), e) in enumerate(zip(acc, ex)):
            e = Q(e) * (Q(ex[3]) if ch < 3 else 1)                        # blended over (0, 0, 0, 0)
            if not lo <= e <= hi:
                problems.append(f"case {k} ({c['name']}) channel {ch}: exact {float(e)} outside [{float(lo)}, {float(hi)}]")
            if (hi - lo) / L.ulp16(hi) > c["span"]:
                problems.append(f"case {k} ({c['name']}) channel {ch}: {float((hi - lo) / L.ulp16(hi)):.1f} f16 wide")
        rows.append((c, acc, ex))
    # What the ranges must tell apart: each picture, the sides, the joints, and the highlight's old denominator.
    for a, b in ((0, 1), (2, 3), (2, 4), (5, 6), (0, 9), (2, 10), (0, 13), (0, 14), (15, 16)):
        if all(rows[a][1][ch][0] <= rows[b][1][ch][1] and rows[b][1][ch][0] <= rows[a][1][ch][1] for ch in range(4)) \
                and (a, b) not in ((0, 9), (2, 10)):
            problems.append(f"cases {a} and {b} can't be told apart")
    return rows, problems


def render(rows, dome, apart):
    out = ["# model_cases.cyr — generated by scripts/oracle/gen_model.py; do not edit (regenerate: python3 -I -B",
           "# scripts/oracle/gen_model.py .). Each lit case of tests/gpu_model_pipeline.cyr: its inputs and the f16 values",
           "# (bits, inclusive) each channel may hold, derived from WGSL's and Vulkan's rules (see the script's docstring).",
           "", "# The number of cases.", "fn moc_count(): i64 {", f"    return {len(rows)};", "}", "",
           "# Case k into out, 80 words: 0 the SrModelMaterialUniforms' 12 f32 (bits) and its alpha mode; 13 the normal (3,",
           "# bits); 16 the light's direction (3), colour (3) and intensity, bits; 23 the ambient intensity (bits); 24 the",
           "# irradiance and 27 the prefiltered texel (3 f16 bits each); 30 the LUT's two bytes; 32 the five pictures' texels",
           "# (RGBA8 words, base, rough, normal, occlusion, emissive), 37 a bit for each that is there; 38 bit 0 from",
           "# behind and two-sided, bit 1 the mesh wound clockwise; 39 u mirrored; 40 a joint's 16 f32 (bits), 56 whether",
           "# there is one; 57 the f16 ranges (lo, hi) of r, g, b, a; 65 whether the normal picture is BC5 (slope-bc5.ktx2).",
           "fn moc_case(k, out) {", "    memset(out, 0, 640);"]
    b32, b16 = L.bits32, L.f16_bits

    def record(c, acc):
        w = {}
        nums = c["factor"] + c["emissive"] + [0.5, c["metallic"], c["roughness"], c["normal_scale"], c["occlusion_strength"]]
        for i, x in enumerate(nums):
            w[i] = b32(x)
        w[12] = c["alpha_mode"]
        for i, x in enumerate(c["normal"] + c["light_dir"] + c["light_color"] + [c["intensity"], c["ambient"]]):
            w[13 + i] = b32(x)
        for i, x in enumerate(c["irradiance"] + c["prefiltered"]):
            w[24 + i] = b16(Q(x))
        w[30], w[31] = c["lut"]
        for i, name in enumerate(("base", "rough", "normal", "occlusion", "emissive")):
            p = c["pictures"][name]
            if p:
                w[32 + i] = p[0] | p[1] << 8 | p[2] << 16 | p[3] << 24
                w[37] = w.get(37, 0) | 1 << i
        w[38], w[39] = c.get("back", 0) | 2 * (c.get("back", 0) | c.get("cw", 0)), c.get("mirror_u", 0)
        if c.get("joint"):
            w[56] = 1
            for i, x in enumerate(c["joint"]):
                w[40 + i] = b32(x)
        for ch, (lo, hi) in enumerate(acc):
            w[57 + 2 * ch], w[58 + 2 * ch] = b16(lo), b16(hi)
        w[65] = c.get("xy", 0)
        return [f"store64(out + {i * 8}, 0x{x:X});" for i, x in sorted(w.items()) if x]
    for k, (c, acc, ex) in enumerate(rows):
        out += [f"    if (k == {k}) {{", f"        # {c['name']}",
                "        # exact value at the centre (r, g, b, a): " + ", ".join(f"{float(e):.7g}" for e in ex)]
        out += ["        " + line for line in record(c, acc)]
        out += ["    }"]
    out += ["    return out;", "}", "",
            "# What the domes of tests/gpu_ktx2.cyr are drawn with, as moc_case: no pictures, and no ranges.",
            "fn moc_dome_case(out) {", "    memset(out, 0, 640);"]
    out += ["    " + line for line in record(_c("domes", **DOME), [])]
    out += ["    return out;", "}", "",
            "# The domes of tests/gpu_ktx2.cyr, a word for each pixel, row by row: the f16 range of its grey (lo, hi) for",
            "# dome-bc5.ktx2 in the low half, and for dome-bc7.ktx2 in the high one. The two pictures' exact values are",
            f"# {float(apart[1]):.4f} apart on the average and {float(apart[0]):.4f} at the most.", "var _moc_dome: i64[256] = {"]
    words = [f"0x{b16(a) | b16(b) << 16 | b16(c) << 32 | b16(d) << 48:016X}" for a, b, c, d in dome]
    out += ["    " + ", ".join(words[i:i + 5]) + ("," if i + 5 < 256 else "") for i in range(0, 256, 5)]
    out += ["};", "", "# Pixel k's word of the domes.", "fn moc_dome(k): i64 { return _moc_dome[k]; }", ""]
    return "\n".join(out)


def main():
    rows, problems = derive()
    dome, apart, wrong = domes()
    problems += wrong
    for p in problems:
        print("gen_model:", p)
    text = render(rows, dome, apart)
    if CHECK and not problems:
        with open(OUT, encoding="utf-8") as f:
            if f.read() != text:
                print("gen_model: tests/model_cases.cyr is stale (run without --check)")
                return 1
        print(f"gen_model: ok ({len(rows)} cases and two domes, every exact value inside its accepted range)")
        return 0
    if not CHECK:
        for c, acc, ex in rows:
            print(f"  {c['name']}:", "  ".join(f"[{float(lo):.6g}, {float(hi):.6g}]∋{float(Q(e) * (Q(ex[3]) if i < 3 else 1)):.6g}"
                                               for i, ((lo, hi), e) in enumerate(zip(acc, ex))))
        if not problems:
            with open(OUT, "w", encoding="utf-8") as f:
                f.write(text)
            print("gen_model: wrote tests/model_cases.cyr")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
