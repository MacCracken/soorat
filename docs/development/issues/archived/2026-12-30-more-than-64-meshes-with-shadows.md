# More than 64 meshes that throw a shadow

**Status:** ✅ **RESOLVED** in 2.1.2 (2026-12-30). See Resolution at the end.
**Placement:** unpinned.
**Discovered:** 2026-12-30, levels in kiran (phase 8.1).
**Severity:** Medium: a gap, and nothing says that something is missing.
**Affects:** soorat 2.1.1 (tag `2.1.1`), `SrShadowPipeline_render_slots`.
**Needed by:** kiran 2.0.0. It has a stand-in (`src/card.cyr`, `UPSTREAM(L52)`).

## Summary

`SrShadowPipeline_render_slots` takes up to `SR_DRAW_SLOTS` (64) meshes and clears the map each time. After a second call the shadows of the first are gone. `SrMeshPipeline` has a call with which a second pass keeps what is there.

## What kiran does meanwhile

From the second time on it begins the pass itself, with `GPU_LOAD_LOAD` for the depth, and records with `_sr_shp_bind_slot` and `_sr_shp_record`.

## What would do

A parameter, or a second function, that says whether the map is cleared, as the mesh pipeline has it.

While at it: what is cut out by its picture (`alphaMode` `MASK`: leaves, a fence) throws the shadow of its whole square, since the shadow shader knows no picture. For that it would need the picture, the texture coordinates and a `discard`.

## Resolution

**2.1.2.** `SrShadowPipeline_render_slots_load(p, ctx, shadow_map, meshes, count, load_depth)`: with `load_depth` 1 it
keeps what is in the map, with 0 it clears it, the words `SrMeshDrawParams` has. `SrShadowPipeline_render_slots` is that
with 0, unchanged for who calls it. Each call submits its pass, so the 64 slots are free again when it returns.

**Cut-out shadows:** the new model pipeline's `SrModelPipeline_render_shadows` (see
`2026-12-30-a-pipeline-for-meshes-that-bones-bend.md`, beside this) leaves out what a `MASK` material's picture cuts
out. `SrShadowPipeline` itself still knows no pictures.

Tests: `tests/gpu_shadow.cyr` puts 80 meshes into one map with two passes, and `tests/gpu_model_pipeline.cyr` looks at
the cut-out ones, texel by texel on the Radeon.
