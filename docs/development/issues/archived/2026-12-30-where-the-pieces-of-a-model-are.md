# Where the pieces of a model are, and of what they are

**Status:** ✅ **RESOLVED** in 2.1.2 (2026-12-30). See Resolution at the end.
**Placement:** unpinned.
**Discovered:** 2026-12-30, models in kiran (phase 8.1).
**Severity:** Medium: a gap, and no mistake.
**Affects:** soorat 2.1.1 (tag `2.1.1`), `sr_load_gltf_meshes` and `sr_load_gltf_animations`.
**Needed by:** kiran 2.0.0. It has a stand-in (`src/models.cyr`, `UPSTREAM(L49)`).

## Summary

`sr_load_gltf_meshes` gives the shapes of a file, its pictures, and for each shape the number of its material. To draw the model one needs more, which the reader has at hand and doesn't hand out:

1. **Where each shape is.** The nodes with their transforms, which of them have a mesh and a skin, and which are in the scene that the file is to be seen with. A mesh can be on several nodes.
2. **The materials**: `baseColorFactor`, `metallicFactor`, `roughnessFactor`, the picture of `baseColorTexture`; `alphaMode` with `alphaCutoff`; and `doubleSided`.
3. **Which bones bend each vertex**: `JOINTS_0` and `WEIGHTS_0`, in the order in which the vertices come out. Without normals in the file each triangle gets vertices of its own, so that order isn't that of the file.
4. **What the bones hang on that is no bone.** A skeleton often hangs on a node that turns or scales it. `SrSkeleton` begins at its first joint and leaves that out, so the figure lies on its side or is a hundred times too large.

## What kiran does meanwhile

It takes all of it from what the reader leaves behind after a call: `_sr_gl_root`, `_sr_gl_item`, `_sr_gl_n`, `_sr_gl_attr`, `_sr_gl_read`, `_sr_gl_rd`, `_sr_gl_norm`, `_sr_gl_ctype`, `_sr_gc_par`, `_sr_gc_comp`, `_sr_gc_csize`, `_sr_gl_joint`, the constants `SR_GL_C_*`, and `_sr_jopt` with its kind. Each of these names can change with any version, and none of it works when two threads read files at once.

## What would do

A function that gives the model as a whole: its pieces, each with its shape, its place as a matrix, its material and its skin, or -1; the materials with all of the above; the weights as `SrSkinnedVertex3D` has them; and for each skeleton the matrix above its roots.

And for the card: the mesh pipeline leaves out the backs of triangles. For `doubleSided` one is needed that doesn't, and that turns the normal around for them. kiran puts such triangles into the shape twice.

## Resolution

**2.1.2.** `sr_load_gltf_model(bytes, len, a, out)` (`src/gltf_scene.cyr`, in the `gltf` and `gpu-gltf` bundles) reads
a file once and gives all of it, in the caller's memory: an `SrGltfModel` with

1. `pieces`: for each shape on a node of the scene to be seen, which mesh, which node, its place as a matrix (each number
   exact and rounded once), its skin or −1, and whether it is mirrored, so that its triangles go round the other way
   (`SrModelPipeline` sees that by itself);
2. `materials`: all the numbers, `alphaMode`, `alphaCutoff`, `doubleSided`, and all five pictures with their samplers;
3. `skinned`: for each mesh its vertices as `SrSkinnedVertex3D`, in the order the mesh has them, or 0;
4. `above`: for each skeleton a matrix for each joint, that of what its root hangs on.
   `SrSkeleton_compute_joint_matrices_above(sk, above, out)` works out the joints with it.

Beside them are the meshes, pictures, skeletons and clips of the two loaders, unchanged. A node with a mesh may lie 128
nodes deep, and a file crafted to keep the reader busy is refused. The reader is still for one thread at a time, but nothing is taken from it after the call any more, so a lock
around the call is enough.

**For the card:** `SrModelPipeline` draws a material with `two_sided` 1 from behind as well, with its normals turned
round there. `SrMeshPipeline` is as it was.

Tests: every fixture's pieces, places, materials, weights and armatures against an independent model of the
specification (`validate.py`'s `gl_model_ref`, 469 rows); `tests/gltf_scene.tcyr`; and a figure on a turned armature a
hundredth as large, loaded and drawn on the Radeon (`tests/gpu_model_pipeline.cyr`).
