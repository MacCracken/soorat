# Pictures for more than the colour of a surface

**Status:** ✅ **RESOLVED** in 2.1.2 (2026-12-30). See Resolution at the end.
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

## Resolution

**2.1.2.** `SrModelPipeline`'s materials take the five pictures, and `SrModelMaterialUniforms` has `emissive_factor`,
`normal_scale`, `occlusion_strength`, `alpha_cutoff` and `alpha_mode` beside what `SrMaterialUniforms` had. An
`SrGltfMaterial` begins with one, so what the loader gives can go to `SrModelMaterial_new` as it is. Each picture is 0
for none; then it is a white point, and the vertices' own normals count exactly (a flat blue point in 8 bits is off by
1/255). The directions for the normal picture come from the derivatives, as proposed, also where the texture
coordinates are mirrored.

**Two things are other than asked:** it is a pipeline of its own, since `SrMeshPipeline`'s material group with ten more
places would refuse the groups its callers make today; and the numbers are in the material's group with the pictures,
so that every mesh of a pass can have a material of its own.

**The highlights of smooth surfaces are brighter than `SrMeshPipeline`'s,** and right: `pbr.wgsl` adds 1e-7 to the GGX
term's denominator, which makes a highlight's peak 4.2 times too dark at roughness 0.1 and 4,858 times at 0.04 (an open
point of the roadmap). `model.wgsl` doesn't. From roughness 0.2 on the difference is below 1.2 %. Metal of roughness 0 gives
a peak some 31,000 times as bright as its light, so a limit on brightness, or bloom, may have to be looked at again.

Tests: `tests/gpu_model_pipeline.cyr` compares each picture, and all of them together, with the values
`scripts/oracle/gen_model.py` derives from the specifications.
