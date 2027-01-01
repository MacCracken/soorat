# Ground of several materials (texture splatting)

**Status:** ✅ **RESOLVED** in 2.6.0 (2027-01-01). See Resolution at the end.
**Placement:** `shaders/model.wgsl` or a shader of its own, `src/terrain.cyr`, the material's bind group.
**Discovered:** 2026-12-31, from kiran. The maintainer decided the same day that terrain goes on kiran's roadmap.
**Severity:** Low: nothing is wrong, and nothing waits for it today.
**Affects:** soorat 2.5.0.
**Needed by:** kiran 2.5.0, for ground from a height map, and salai, whose terrain panel has a paint brush that does nothing yet.

## Summary

`sr_create_terrain_mesh` makes the ground from heights, and it is drawn with one material like any other mesh. Ground needs several that go over
into each other: grass, rock on the slopes, sand at the water, a path that somebody has painted.

## What would do

1. **Four materials, mixed by a picture of weights** that lies across the whole ground, one channel for each. Each has its colour, its normals,
   and its roughness with metalness, as hada writes them, and repeats after a width in metres of its own.
2. **Mixed by height as well**, when the materials bring one: sand then fills the gaps between stones first, and doesn't shine through them.
3. **The same lights, shadows and ambient light** as other models have.
4. **Weights that change while it runs**, a part of the picture at a time, so that an editor can paint.
5. **Ground in parts**, each with its own simpler meshes for far away. One mesh for a large level is too much for near and far alike. It fits
   2.7.0, large levels.

## What comes from elsewhere

| What | From | Today |
|---|---|---|
| Pictures of a material, with their smaller copies | hada | there, one file for each. Several layers in one KTX2 file are on its roadmap |
| Arrays of textures with smaller copies | mabda | refused; on its roadmap ("Mipped array / cube loads"). Without them, far ground shimmers |
| Ground that things collide with | impetus | accepted, but without contacts; on its roadmap |

With single textures in place of arrays, four materials take 12 of them, beside those that the shader has for shadows and ambient light. Whether
all fit into what every graphics card has to offer has not been counted here.

## Resolution

2.6.0 has the first four: `SrGroundPipeline`, `SrGroundMaterial` and `SrGroundUniforms` (`src/ground.cyr`,
`shaders/ground.wgsl`), with `SrTextureLayers` (`src/layers.cyr`) for the pictures; ADR 0002 #108.

1. **Four materials by a picture of weights**, one channel for each, across the mesh's texture coordinates from 0 to 1.
   Each has its colour, normals (in two or three parts) and roughness with metalness, and a width in metres after
   which it repeats.
2. **By height as well**: a fourth set of pictures, in red, and a number for how soft the edges are.
3. **The same light**: the shader calls the model shader's functions.
4. **Weights that change**: `SrTexture_write_rect` writes a part of them.
5. **Ground in parts** for near and far is on the [roadmap](../../roadmap.md), with large levels (2.7.0).

**Counted:** with single textures, four materials would take 16 of them, the weights one, and shadows and ambient light 9
more: 26, where every card offers 16. So they are layers. mabda makes no arrays with smaller copies, but it makes cubes with them,
and a cube's six faces can be looked at as an array of six layers. So `SrTextureLayers` holds up to six pictures with
all their smaller copies, and far ground doesn't shimmer. It takes one KTX2 file for each, as hada writes them today.
With occlusion and the clouds' cover the ground reads 16 textures, and there is no room for another.

**Tested** in tests/gpu_ground.cyr: each pixel against the mixture worked out in f64, and ground of one material against the
same surface drawn as a model.
