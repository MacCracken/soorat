# A pipeline for meshes that bones bend

**Status:** open.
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
