# Ground of several materials (texture splatting)

**Status:** open, a request for later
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
