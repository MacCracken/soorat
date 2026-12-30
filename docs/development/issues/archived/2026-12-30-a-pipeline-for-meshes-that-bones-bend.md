# A pipeline for meshes that bones bend

**Status:** ✅ **RESOLVED** in 2.1.2 (2026-12-30). See Resolution at the end.
**Placement:** unpinned.
**Discovered:** 2026-12-30, figures in kiran (phase 8.1).
**Severity:** Medium: a gap. Rust 1.x has the same one.
**Affects:** soorat 2.1.1 (tag `2.1.1`).
**Needed by:** kiran 2.0.0. It has a stand-in (`src/figures.cyr`, `UPSTREAM(L51)`).

## Summary

There is `pbr_skinned.wgsl`, `SrSkinnedVertex3D` and `SrJointUniforms`, and nothing that draws with them.

## What kiran does meanwhile

It bends each corner itself, before the card gets it: 0.24 µs for each corner, so 2.4 ms in each frame for a figure with 10,000. And all of them go to the card again in each frame.

## What would do

A pipeline like `SrMeshPipeline`, with the same groups and one more for the bones, with slots for as many figures as there are for meshes; and one for the shadow pass, or the shadow of somebody who walks stands still. A figure is up to `SR_MAX_JOINTS` matrices of 64 bytes, 8 KB.

## Resolution

**2.1.2.** `SrModelPipeline` (`src/model_pipeline.cyr`, `shaders/model.wgsl`), in every bundle with the GPU half. It has
64 slots for figures beside the 64 for meshes; `SrModelPipeline_update_figure_at(p, ctx, figure, joints)` writes one, no
more of it than the figure has joints, and the same bends it in both passes: `SrModelPipeline_draw` (or
`_draw_into_pass`) and `SrModelPipeline_render_shadows`. An `SrModelDraw` says which mesh, material, slot and figure a
draw takes, or figure −1 for a mesh nothing bends, so both kinds go into one pass. `SrMesh_new_skinned` puts the vertices
on the card.

**One thing is other than asked:** the bones are in group 0, by a dynamic offset, and not in a group of their own.
WebGPU has four groups, and with the light from all sides all four are taken.

A normal is turned by the inverse transpose of the joints' matrix, which a joint that stretches needs; `pbr_skinned.wgsl`
(Rust's, still in no pipeline) uses the matrix itself. A joint past the figure's count has no part in a vertex, where
that shader takes the last joint for it.

Tests: `tests/gpu_model_pipeline.cyr` on the Radeon, 184 checks, which 22 of 23 deliberate breaks of the shader and
the pipeline fail.
