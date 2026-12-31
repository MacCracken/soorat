#!/usr/bin/env python3
"""Class G's corpus sprite scene (ADR 0003 #7; decided 2026-12-30: Direct3D's published bounds for the sRGB decode and for
the blend): the bytes a conforming device may hold for `sprite_grid` of tests/golden/render/scenes.json, derived, never
measured. Writes tests/sprite_grid_cases.cyr, which tests/gpu_grid.cyr includes.

    python3 -I -B scripts/oracle/gen_sprites.py .           # write tests/sprite_grid_cases.cyr
    python3 -I -B scripts/oracle/gen_sprites.py . --check   # exit 1 if it is stale or a self-check fails

**The scene.** 36 tinted, mostly translucent sprites of 16 × 16 pixels on whole pixels, each showing all or a part of a
4 × 4 sRGB atlas sampled nearest, then three of 40 × 40 over them in z-order, the lowest turned by half a radian; into a
128 × 128 Rgba8UnormSrgb target cleared to (⅛, ⅛, ¼, 1), blended by source alpha.

**The colour rules.** WebGPU and Vulkan name no number for an sRGB conversion or for a blend; these are the Direct3D 11.3
functional specification's, taken as the scene's stated assumption, as its 0.6 for stores was at M9 (gen_grid.py):
- *Decode* (3.2.3.7, SRGB → FLOAT): "a tolerance of 0.5f ULP (on the SRGB side)", 0 and 1 exact: the texel byte t reads
  as some linear value whose sRGB encoding lies in [t − 0.5, t + 0.5]/255. A texel's alpha is a unorm: exact (3.2.3.2).
- *Store* (3.2.3.8, FLOAT → SRGB): "0.6f ULP (on the integer side)"; of a unorm the same (3.2.3.6).
- *Blend* (17.5, Blending Precision): for a fixed-point target the values entering are clamped to its range, and "blending
  operations may be performed at equal or more … precision/range than the output format": at worst, then, each value that
  enters is one of the format's own: the source colour converted by the store's rule, alpha as a unorm by its, the
  destination's byte by the decode's. src·a + dst·(1 − a) of those, one a in both places, leaves by the store's rule.
The fragment is the texel times the tint, the tint within 2^-20 of itself (the interpolation assumption, ADR 0003 #7).

**Which texel, and what is covered.** Sprites on whole pixels cover a pixel when its centre lies inside. A nearest
sampler's fixed point has at least 4 bits (Vulkan's least subTexelPrecisionBits), so a coordinate within 1/32 of a texel's
edge (FIXED) may show either texel: of these sprites only the one that spreads 2 × 2 texels over 40 × 40 pixels comes so
near, at 1/40. The turned sprite's corners may snap to 1/16 of a pixel (Vulkan's least subpixel precision, 4 bits): a
pixel whose centre lies within SNAP of its outline may be covered or not, and there a texel's edge is TEXEL wide. Such a
pixel's range is from the lowest to the highest byte of all its possibilities; the script counts them.

The ranges are carried layer by layer, the bytes a layer may leave being the next one's destination. Each pixel's exact
byte (every conversion rounded to nearest) must lie in its range.
"""
import json
import math
import os
import sys
from decimal import Decimal as D, getcontext
from functools import lru_cache

ROOT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("-") else ".")
CHECK = "--check" in sys.argv
OUT = os.path.join(ROOT, "tests", "sprite_grid_cases.cyr")
getcontext().prec = 50

DECODE, STORE = D("0.5"), D("0.6")
DELTA = D(2) ** -20
SNAP = 0.1                                               # pixels: 1/16 each way is within √2/16 of a line
TEXEL = 0.05                                             # texels: 1/32, and the snap's 0.1 pixel at a tenth of a texel
FIXED = 1 / 32 + 2.0 ** -16                              # texels: half of 1/16, and the interpolation's 2^-20
SIZE = 128


@lru_cache(None)
def enc(x):
    """255 × sRGB(x), 0 ≤ x ≤ 1."""
    if x <= D("0.0031308"):
        return 255 * D("12.92") * x
    return 255 * (D("1.055") * (x.ln() * 5 / 12).exp() - D("0.055"))


@lru_cache(None)
def dec(b):
    """The linear value whose encoding is b/255, 0 ≤ b ≤ 255."""
    c = b / 255
    if c <= D("0.04045"):
        return c / D("12.92")
    return (((c + D("0.055")) / D("1.055")).ln() * D("2.4")).exp()


def clip(x, hi=D(1)):
    return min(max(x, D(0)), hi)


@lru_cache(None)
def decoded(b):
    """The values the byte b may read as."""
    if b in (0, 255):
        return D(b // 255), D(b // 255)
    return dec(b - DECODE), dec(b + DECODE)


def stored(lo, hi):
    """The bytes a store of a value in [lo, hi] may write."""
    a = (enc(lo) - STORE).to_integral_value(rounding="ROUND_CEILING")
    b = (enc(hi) + STORE).to_integral_value(rounding="ROUND_FLOOR")
    return max(int(a), 0), min(int(b), 255)


@lru_cache(None)
def layer(dst, texel, tint):
    """The bytes (lo, hi) of one channel after blending over bytes dst: texel (its byte, its alpha's), tint (colour, a)."""
    t = decoded(texel[0])
    near = (1 - DELTA, 1 + DELTA)
    src = clip(t[0] * tint[0] * near[0]), clip(t[1] * tint[0] * near[1])
    src = dec(clip(enc(src[0]) - STORE, D(255))), dec(clip(enc(src[1]) + STORE, D(255)))
    a = D(texel[1]) / 255 * tint[1]
    al = clip(a * near[0] - STORE / 255), clip(a * near[1] + STORE / 255)
    d = decoded(dst[0])[0], decoded(dst[1])[1]
    lo = min(src[0] * x + d[0] * (1 - x) for x in al)
    hi = max(src[1] * x + d[1] * (1 - x) for x in al)
    return stored(lo, hi)


@lru_cache(None)
def exact(dst, texel, tint):
    """The same with every step exact and the store to the nearest byte."""
    a = D(texel[1]) / 255 * tint[1]
    v = dec(D(texel[0])) * tint[0] * a + dec(D(dst)) * (1 - a)
    return int(enc(clip(v)).to_integral_value())


def shown(s, px, py):
    """What sprite s may show at the pixel: a list of texel coordinates, None for not covered."""
    x, y, w, h = s["x"], s["y"], s["w"], s["h"]
    dx, dy = px + 0.5 - (x + w / 2), py + 0.5 - (y + h / 2)
    r = s["rotation"]
    c, n = math.cos(r), math.sin(r)
    lx, ly = dx * c + dy * n + w / 2, -dx * n + dy * c + h / 2            # turned back into the sprite
    inside = min(lx, w - lx, ly, h - ly)
    if inside < -(SNAP if r else 0) or (not r and inside <= 0):
        return [None]
    out = [None] if r and inside < SNAP else []
    ux, uy, uw, uh = s["uv_pixel_rect"] or (0, 0, 4, 4)
    tx, ty = ux + lx / w * uw, uy + ly / h * uh
    at = []
    for t in (tx, ty):
        e = round(t)
        if abs(t - e) < (TEXEL if r else FIXED):
            at.append(sorted({min(max(k, 0), 3) for k in (e - 1, e)}))
        else:
            at.append([min(max(math.floor(t), 0), 3)])
    return out + [(i, j) for i in at[0] for j in at[1]]


def nominal(s, px, py):
    """The texel sprite s shows at the pixel with nothing rounded, or None."""
    c, n = math.cos(s["rotation"]), math.sin(s["rotation"])
    w, h = s["w"], s["h"]
    dx, dy = px + 0.5 - (s["x"] + w / 2), py + 0.5 - (s["y"] + h / 2)
    lx, ly = dx * c + dy * n + w / 2, -dx * n + dy * c + h / 2
    if not (0 < lx < w and 0 < ly < h):
        return None
    ux, uy, uw, uh = s["uv_pixel_rect"] or (0, 0, 4, 4)
    return math.floor(ux + lx / w * uw), math.floor(uy + ly / h * uh)


def derive():
    with open(os.path.join(ROOT, "tests", "golden", "render", "scenes.json"), encoding="utf-8") as f:
        scene = next(s for s in json.load(f)["scenes"] if s["name"] == "sprite_grid")
    r = scene["render"]["sprites"]
    texels = r["texture"]["rgba"]["texels"]
    order = sorted(r["sprites"], key=lambda s: s["z_order"])               # stable, as sort_by_z is
    clear = [D(c) for c in r["clear"]]
    problems, unsure, rows = [], 0, []
    for py in range(SIZE):
        for px in range(SIZE):
            may = [[stored(c, c)] for c in clear[:3]]                     # per channel: the possible (lo, hi)
            sure = [int(enc(c).to_integral_value()) for c in clear[:3]]
            many = False
            for s in order:
                opts = shown(s, px, py)
                if opts == [None]:
                    continue
                many = many or len(opts) > 1
                tint = [D(c) for c in s["color"]]
                for ch in range(3):
                    new = []
                    for o in opts:
                        if o is None:
                            new += may[ch]
                        else:
                            t = texels[o[1] * 4 + o[0]]
                            new += [layer(m, (t[ch], t[3]), (tint[ch], tint[3])) for m in may[ch]]
                    may[ch] = [(min(m[0] for m in new), max(m[1] for m in new))]
                o = opts[-1] if len(opts) == 1 else (nominal(s, px, py) or None)
                if o is None:
                    continue
                t = texels[o[1] * 4 + o[0]]
                sure = [exact(sure[ch], (t[ch], t[3]), (tint[ch], tint[3])) for ch in range(3)]
            unsure += many
            rng = tuple(m[0] for m in may)
            for ch in range(3):
                if not rng[ch][0] <= sure[ch] <= rng[ch][1]:
                    problems.append(f"pixel {px}, {py} channel {ch}: exact {sure[ch]} outside {rng[ch]}")
                if not many and rng[ch][1] - rng[ch][0] > 6:
                    problems.append(f"pixel {px}, {py} channel {ch}: {rng[ch]} is too wide")
            rows.append(rng)
    return order, texels, clear, rows, unsure, problems


def f32b(x):
    import struct
    return struct.unpack("<I", struct.pack("<f", x))[0]


def literal(name, text):
    """`var name = "text";` over as many lines as it takes: adjacent literals joined with + are one."""
    parts = [text[i:i + 100] for i in range(0, len(text), 100)]
    return f'    var {name} = "' + '"\n        + "'.join(parts) + '";'


def render(order, texels, clear, rows):
    kinds = sorted(set(rows))
    index = {k: i for i, k in enumerate(kinds)}
    runs, at = [], 0
    while at < len(rows):
        n = 1
        while at + n < len(rows) and rows[at + n] == rows[at] and n < 255:
            n += 1
        runs.append((n, index[rows[at]]))
        at += n
    out = ["# sprite_grid_cases.cyr — generated by scripts/oracle/gen_sprites.py; do not edit (regenerate: python3 -I -B",
           "# scripts/oracle/gen_sprites.py .). The corpus scene sprite_grid (tests/golden/render/scenes.json): its sprites, its",
           "# atlas, and the bytes (inclusive) each pixel's channels may hold (see the script's docstring). Alpha is 255.",
           "", "const SGR_SPRITES = " + str(len(order)) + ";", f"const SGR_RUNS = {len(runs)};", "",
           "# The atlas's 16 texels (r, g, b, a bytes, 4 × 4, row by row) and the clear colour's 4 f32 bits, into out, 80 bytes.",
           "fn sgr_atlas(out) {"]
    for i, t in enumerate(texels):
        out.append(f"    store32(out + {i * 4}, 0x{t[3]:02X}{t[2]:02X}{t[1]:02X}{t[0]:02X});")
    for i, c in enumerate(clear):
        out.append(f"    store32(out + {64 + i * 4}, 0x{f32b(float(c)):08X});")
    out += ["    return out;", "}", "",
            "# Sprite k in drawing order into out, 15 words: x, y, w, h, the tint (4), z, the rotation (f32 bits, but z), then 1",
            "# and its part of the atlas, x, y, w, h in texels, or 0 for all of it; 0 past the last.", "fn sgr_sprite(k, out) {",
            literal("t", "".join(
                "".join(f"{f32b(float(v)):08x}" for v in (s["x"], s["y"], s["w"], s["h"], *s["color"]))
                + f"{s['z_order']:08x}{f32b(s['rotation']):08x}" + f"{1 if s['uv_pixel_rect'] else 0:08x}"
                + "".join(f"{v:08x}" for v in (s["uv_pixel_rect"] or (0, 0, 0, 0)))
                for s in order)),
            "    if (k < 0 || k >= SGR_SPRITES) { return 0; }",
            "    var i = 0;", "    while (i < 15) {", "        store64(out + i * 8, _sgr_hex(t + k * 120 + i * 8, 8));",
            "        i = i + 1;", "    }", "    return out;", "}", "",
            "# The value of the n hex digits at p.", "fn _sgr_hex(p, n): i64 {", "    var v = 0;", "    var i = 0;",
            "    while (i < n) {", "        var c = load8(p + i);", "        if (c >= 97) { c = c - 39; }",
            "        v = v * 16 + (c - 48);", "        i = i + 1;", "    }", "    return v;", "}", "",
            f"# Run i of the picture's pixels, row by row, into out, 7 words: how many, then lo, hi of r, g, b ({len(kinds)} kinds of",
            "# pixel). 0 past the last.", "fn sgr_run(i, out) {",
            literal("runs", "".join(f"{n:02x}{k:03x}" for n, k in runs)),
            literal("kinds", "".join("".join(f"{v:02x}" for c in k for v in c) for k in kinds)),
            "    if (i < 0 || i >= SGR_RUNS) { return 0; }",
            "    store64(out, _sgr_hex(runs + i * 5, 2));", "    var k = _sgr_hex(runs + i * 5 + 2, 3);", "    var j = 0;",
            "    while (j < 6) {", "        store64(out + 8 + j * 8, _sgr_hex(kinds + k * 12 + j * 2, 2));",
            "        j = j + 1;", "    }", "    return out;", "}", ""]
    return "\n".join(out), len(kinds), len(runs)


def main():
    order, texels, clear, rows, unsure, problems = derive()
    for p in problems[:20]:
        print("gen_sprites:", p)
    if problems:
        return 1
    text, kinds, runs = render(order, texels, clear, rows)
    widest = max(hi - lo for r in rows for lo, hi in r)
    summary = (f"{len(rows)} pixels of {kinds} kinds; {unsure} beside an edge that a device may put on either side; the widest range "
               f"{widest + 1} bytes")
    if CHECK:
        with open(OUT, encoding="utf-8") as f:
            if f.read() != text:
                print(f"gen_sprites: {os.path.relpath(OUT, ROOT)} is stale (run without --check)")
                return 1
        print(f"gen_sprites: ok ({summary})")
        return 0
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(text)
    hist = {}
    for r in rows:
        for lo, hi in r:
            hist[hi - lo + 1] = hist.get(hi - lo + 1, 0) + 1
    print(f"gen_sprites: wrote {os.path.relpath(OUT, ROOT)}: {summary}")
    print("  channels by the number of bytes allowed:", dict(sorted(hist.items())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
