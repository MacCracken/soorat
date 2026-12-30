# More than 64 meshes that throw a shadow

**Status:** open.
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
