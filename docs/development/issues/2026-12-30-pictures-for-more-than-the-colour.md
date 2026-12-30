# Pictures for more than the colour of a surface

**Status:** open.
**Placement:** unpinned.
**Discovered:** 2026-12-30, models in kiran (phase 8.1).
**Severity:** Medium: a gap. Most models from today's tools look flatter than they are.
**Affects:** soorat 2.1.1 (tag `2.1.1`), `pbr.wgsl` and `SrMeshPipeline`.
**Needed by:** kiran 2.0.0 (`src/models.cyr`, `UPSTREAM(L50)`).

## Summary

The shader takes one picture, for the colour. A glTF material can have four more: metalness and roughness, normals, occlusion, and what glows by itself (with `emissiveFactor`).

What that costs today: a file with a `metallicRoughnessTexture` mostly says `metallicFactor` 1, since the picture says where it is none. Without the picture the whole model would be of metal, so kiran takes 0 for all of it then.

## What would do

The four pictures in the material's group, each a single white (or flat blue) point when there is none, and `emissive_factor`, `normal_scale` and `occlusion_strength` in `MaterialUniforms`. `SrVertex3D` has no tangents; they can be worked out in the fragment stage from the derivatives of position and texture coordinates, so that the vertex can stay as it is.
