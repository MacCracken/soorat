# Draw strands of hair

**Status:** done in 2.3.0 (2026-12-30).
**Placement:** the next release, by the maintainer's word (2026-12-30).
**Discovered:** 2026-12-30, hair in tawami (phase 8.5).
**Severity:** Medium: a gap, and no mistake. Rust 1.x has the same one.
**Affects:** soorat 2.2.0.
**Needed by:** tawami 0.6.0 (its S7) and ayatsuri (its R13), which ask for the same. kiran needs it once it has a component for hair.

## Summary

tawami 0.6.0 moves a head of hair and hands out the hairs that are to be seen: 10,000 and more, as rows of points with a breadth, new ones in each frame. Nothing in soorat draws them. `SrLinePipeline` draws lines without light, all equally thin. `SrModelPipeline` takes meshes that stay as they are; as triangles of an `SrMesh`, each hair would have to be turned to the eye on the processor, and the mesh made anew in each frame, with six times the bytes.

soorat needs nothing of tawami for this. What comes in are plain f32s.

## What comes in

`tawami_hair_drawn` writes, for each point, four f32s: x, y, z and the breadth, all in metres. That is one `vec4<f32>`, 16 bytes, with nothing between them. The rows go hair by hair, each from its root to its end, and every hair has the same number of points.

| | hairs | points each | bytes in a frame |
|---|---|---|---|
| a head that is near | 10,000 | 33 | 5.3 MB |
| the same with one piece for each link | 10,000 | 17 | 2.7 MB |
| one that is far away | 1,000 | 17 | 0.27 MB |

- How many hairs and points there are may change from frame to frame, up to a largest number that is known when the head is made.
- A hair is 0.5 mm broad at its root and 0.1 mm at its end, by default. When fewer are drawn, each is broader, up to 4 mm.
- The places are those of the figure's own world. So the draw needs a model matrix, as a mesh has.

## What tawami does meanwhile

Nothing in real time. A program of some 130 lines, `scripts/probes/hair/picture.cpp` in tawami, draws [six heads](https://github.com/MacCracken/tawami/blob/main/docs/images/hair.png) from such rows on the processor. It is there to look at, and has the light and the shade of below in a few plain lines.

## What would do

A pipeline of its own, beside `SrModelPipeline`, that can go into the same pass. What is most important comes first.

**1. Ribbons that face the eye.** Two triangles for each piece between two points of one hair. The rows can lie in a storage buffer that the vertex shader reads by `vertex_index` (`gpu_bgl_storage`, read-only, and `gpu_render_pass_draw_vertices`), so no index buffer and no second copy is needed. A corner lies half a breadth from its point, across both the hair and the way to the eye. The hair's direction at a point is best taken from the points before and after it: then neighbouring pieces share their corners, and a bend has no gaps. The last point of one hair and the first of the next aren't joined.

**2. Hairs that are thinner than a pixel.** That is the usual case, and not the exception. On 1,080 lines with a field of view of 60 degrees a hair is as broad as this, in pixels:

| away | 0.5 mm | 0.1 mm | 4 mm |
|---|---|---|---|
| 0.5 m | 0.94 | 0.19 | 7.5 |
| 1 m | 0.47 | 0.09 | 3.7 |
| 3 m | 0.16 | 0.03 | 1.2 |

Drawn as they are, such ribbons break into dots that flicker when anything moves. The usual cure is to draw a ribbon no thinner than one pixel, and to let it cover only as much of it as it is really broad, 0.47 at 1 m. How that part is shown is soorat's to choose:
   - alpha to coverage in a pass with several samples (`gpu_pipeline_desc_multisample` can do it, and nothing in soorat uses it yet): needs no order, and smooths the edges of all else in the pass, too. But every pipeline in that pass then has to have as many samples, and with four of them it only knows quarters of a pixel, so the thinnest hairs need a pattern as well;
   - a pattern that drops pixels by that part: needs no order and no samples, but it is grainy without the temporal smoothing on the roadmap;
   - blending: needs the hairs in order from back to front, which 10,000 that cross each other don't have.

**3. The light of hair.** A hair has no surface normal, only a direction `t`. By Kajiya and Kay ("Rendering Fur with Three Dimensional Textures", 1989), with `l` to the light and `e` to the eye:

- diffuse: `sin(t, l)`;
- shine: `max(0, sin(t, l) * sin(t, e) - cos(t, l) * cos(t, e)) ^ n`, with `n` from about 20 to 100.

For each hair pass: a colour at the root and one at the end, how strong the shine is and what colour it has, `n`, and how much the colour differs from hair to hair. Without that last one a head looks as if it were in one piece. The lights, the shadow map and the light from all sides should be those of `SrModelPipeline`, so that a head fits its figure. Marschner and others ("Light Scattering from Human Hair Fibers", 2003) is better and can come later.

**4. Shade within the hair, and from it.** I drew the same head without it, and it went flat and far too bright. Without the shine it looked like straw. Two parts:
   - *Hair throws shadows*, on the shoulders and on itself: the same ribbons in the shadow pass, facing the light there.
   - *Light fades in hair, and doesn't stop at the first one.* A yes or no from the shadow map makes everything behind the outermost hairs dark. It should do to let light fade by how deep a point lies behind the first hair that the map has: `exp(-k * depth)`. `picture.cpp` counts the hair on the way to the light on a grid instead, which is dearer.

A suggestion for the calls; the names are soorat's:

```text
SrHairPipeline_new(ctx, surface_format): Result
SrHairRows_new(ctx, hairs, points): i64                      # room for the most there will be; made once
SrHairRows_update(rows, ctx, data, hairs, points): i64       # in each frame: 16 bytes for each point
SrHairPipeline_draw_into_pass(p, ctx, pass, draw, shadow_bind_group, ibl_bind_group): i64
SrHairPipeline_render_shadows(p, ctx, shadow_map, draws, count, load_depth): i64
```

WebGPU has four groups, and `SrModelPipeline` takes all of them. Hair needs no pictures, so its rows and its look fit where a mesh has its material (group 1).

If all of it is too much for one release, 1 to 3 already make hair that can be used, and 4 can follow.

## How it can be checked

All of these have answers that don't come from the shader:

- **Breadth.** A straight hair that is `b` broad and `d` away covers `b * h / (2 * d * tan(fov / 2))` pixels across, `h` being the lines of the picture. It is the same from every side around the hair.
- **Thin ones.** Where that is less than a pixel, what it covers in all is still in proportion to it, on the average over its length: a hair that goes twice as far away covers half as much of each row of the picture, and doesn't vanish and come back while it moves by parts of a pixel.
- **Light.** The shine is strongest where the angle from the hair to the light and that from the hair to the eye add up to 180 degrees, and it is the same when the hair's direction is turned round. A hair that points at the light has no diffuse part.
- **No bridges.** Two hairs far apart have nothing between them.
- **No gaps.** A bent hair is in one piece, with any number of points.
- **A smaller head after a larger one**, in the same rows: nothing of the old one is left.
- **Meshes** in the same pass keep every byte.

For a real head, tawami's `docs/examples/hairs.cyr` makes one with 6,000 hairs, and its `scripts/probes/hair/shots.cyr` writes one to standard output: standing, walking, turning or in the wind. Its first line says how many hairs and points there are, then come three lines with the head, the neck and the shoulders, and then the rows.

## Related

`2026-12-30-change-the-points-of-a-mesh.md`: a cloth that moves needs a mesh whose points can be changed. It is no part of this, but the two may share how they bring new points to the card.

## Resolution (2.3.0)

All four parts (`src/hair.cyr`, `shaders/hair.wgsl`; ADR 0002 #95). The calls:

```text
SrHairPipeline_new(ctx, surface_format, samples): Result         # samples: 1, or 4 for smooth edges
SrHair_new(p, ctx, look, hairs, points): Result                  # room for hairs × points points; made once
SrHair_update(h, ctx, rows, hairs, points): i64                  # in each frame, before the shadows
SrHair_update_look(h, ctx, look): i64
SrHairPipeline_update_camera_at(p, ctx, slot, camera, width, height): i64
SrHairPipeline_update_caster_at(p, ctx, slot, uniforms): i64
SrHairPipeline_update_lights, _update_shadow_pass, _update_cascades    # as SrModelPipeline's
SrHairPipeline_draw_into_pass(p, ctx, pass, draw, shadow_bind_group, ibl_bind_group): i64
SrHairPipeline_draw(p, ctx, params, draws, count): i64           # the same in a pass of its own
SrHairPipeline_render_shadows(p, ctx, shadow_map, draws, count, load_depth): i64
```

1. **Ribbons**, as described. The points before and after give the direction for the light; the corners lie on the line
   that halves the angle between two pieces, a little further out, so that a hair is as broad in a bend as elsewhere.
2. **Thin hairs**: the second way, a pattern, and with four samples in a pixel the first as well, by the same pattern. It
   runs along the hair and not over the picture, so that it is right in every direction to within three rows, and doesn't
   change while a hair moves sideways. With one sample it is grainy near by; four samples take most of that.
3. **Light**, as described. The colour is meant like a surface's base colour: a hair straight across the light is as
   bright as a surface that faces it. `SrHairLook_default` makes brown hair. The light from all sides gives a hair its
   colour, and no shine yet (roadmap); a white hair under a white sky is as bright as the sky.
4. **Shade**: `e^(−fade · depth)` behind the first thing that the shadow map has, in metres. 90 for each metre is the
   default, near to what `picture.cpp` counts for ten thousand hairs. The depth also counts from a surface: a hair right
   behind a thin wall is still a little lit, for some 2 cm.

How thick hair is in the shadow map follows from its breadth too, so shoulders get as much shade as the hair above them
covers.

With tawami's own head (`shots.cyr`, 10,000 hairs) at 1080p from a metre away, on the Radeon in a Ryzen 7 5800H: about
5 ms with 17 points each and 7 with 49, the shadows included; with four samples 10 and 12.

Everything under "How it can be checked" is, in `tests/gpu_hair.cyr`; the light by ranges that
`scripts/oracle/gen_hair.py` derives from the angles.
