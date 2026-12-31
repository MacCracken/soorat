# Change the points of a mesh

**Status:** done in 2.3.0 (2026-12-30).
**Placement:** the next release, beside `2026-12-30-draw-strands-of-hair.md`, if it fits. That one goes first: nothing waits for this before tawami is in the engine.
**Discovered:** 2026-12-30, hair in tawami (phase 8.5). It has been in tawami's plan since its beginning.
**Severity:** Low to medium: a gap, and no mistake. Rust 1.x has the same one.
**Affects:** soorat 2.2.0, `SrMesh`.
**Needed by:** tawami 0.7.0 (its S2, phase 7.2): cloth, sheets of metal and soft solids on the screen. Whatever else has a surface that moves can use it too, as the water of `sr_shallow_water_to_mesh`.

## Summary

`SrMesh_new` puts a mesh on the card, and there is no call that changes it afterwards. A cloth in the wind has other places and other normals in every frame. So its mesh has to be dropped and made anew each time, which is two new buffers, though the triangles are mostly the same. On mabda's native backend dropping a buffer also waits until the card has done all its work.

Bones don't help here: a cloth has as many of its own as it has points.

## What goes around it today

The buffers are made with `COPY_DST`, so a caller can write to them past soorat:

```text
gpu_buffer_write(ctx, load64(mesh), 0, vertices, vertex_count * 48);
```

I read that from the code and haven't run it. It leans on what is inside an `SrMesh`, and it only does for as many points as the mesh was made with.

## What changes, and how often

| | in each frame | now and then |
|---|---|---|
| a cloth, a flag, a sheet | places and normals of all points | |
| a jelly, a ball of rubber | the same, for the corners of its surface | |
| a cloth that tears, a solid that breaks | the same | more points, which come after the others, and other triangles |

Texture coordinates and colours stay. A cloth of 32 × 32 points is 49 KB of `SrVertex3D` and 23 KB of indices, and a solid with 1,536 corners 74 KB. When a cloth tears a point becomes two, so the number of points is only known up to a bound.

A cloth is one layer and is seen from both sides. `SrModelMaterial_new` with `two_sided` does that already, so nothing is needed for it.

## What would do

Three calls. The names are soorat's:

```text
SrMesh_new_room(ctx, vertex_room, index_room): i64             # empty, with room for so many
SrMesh_update(mesh, ctx, vertices, vertex_count): i64          # new vertices; the triangles stay
SrMesh_update_indices(mesh, ctx, indices, index_count): i64    # new triangles, and how many are drawn
```

- **An `SrMesh` then has to know how much room it has.** Two more fields behind the present three would leave the old ones where they are. `SrMesh_new` can fill them in as well, so that any mesh can be updated.
- **More than there is room for is refused**, with `SR_ERR_OTHER`, and the mesh stays as it was. Whoever tears a cloth makes a larger one then. A mesh that grows by itself would be more comfortable, and isn't needed.
- **No triangles at all** should draw nothing, as an empty mesh does today. `gpu_buffer_write` refuses 0 bytes, so that case is soorat's.
- **When it counts.** A write to the queue comes before all that is submitted after it. So a mesh that is updated twice before one submit is drawn with the later points both times, also where the first draw was recorded earlier. That is worth a line in the comment: update once in a frame, before the first pass, and the shadow pass and the colour pass see the same. On the native backend a write waits for what the card still has to do, so it's best to do all of them together.
- **Meshes of `SrMesh_new_skinned`** have 96 bytes for each vertex and not 48. Either the mesh knows that too, or the call refuses them.

Parts of a mesh (from which vertex on) aren't needed by tawami, nor places and normals in a buffer of their own: that would halve the bytes, but it changes every pipeline's vertex layout.

## How it can be checked

- A triangle that is moved is drawn where one that was made there is, byte for byte, in the colour pass and in the shadow map.
- New indices: a square that loses one of its two triangles, and gets it back.
- One vertex or index more than there is room for is refused, and the next picture is the old one.
- 1,000 updates make no new buffers.
- A mesh of today, made with `SrMesh_new` and never updated, is drawn as before.

`docs/examples/flag.cyr` in tawami moves a flag in the wind, for a scene that looks like something.

## Related

`2026-12-30-draw-strands-of-hair.md` needs new points in each frame as well, but from a storage buffer and in another form. Room that is made once, and an update that is refused when it is too large, are the same in both.

## Resolution (2.3.0)

As proposed: `SrMesh_new_room(ctx, vertex_room, index_room)`, `SrMesh_update(mesh, ctx, vertices, vertex_count)` and
`SrMesh_update_indices(mesh, ctx, indices, index_count)` (`src/mesh_pipeline.cyr`; ADR 0002 #93).

- `SrMesh` has three more words behind its three, a vertex's size and the two rooms. `SrMesh_new` fills them too, so every
  mesh can be updated, for as many points as it was made with.
- `SrMesh_new_skinned`'s meshes know that a vertex of theirs has 96 bytes, and can be updated as well.
- More than there is room for gives `SR_ERR_OTHER`, and the mesh stays as it was. No indices draw nothing.
- When it counts stands in the comment of `SrMesh_update`, and a test shows it: a draw that was recorded before the update
  is drawn with the later points.

Writing to `load64(mesh)` past soorat, as described above, still does what it did.

Checked on the card, as listed above: `tests/gpu_mesh.cyr` (byte for byte, colours and depths), `tests/gpu_shadow.cyr`,
`tests/gpu_model_pipeline.cyr`; without one in `tests/mesh_pipeline.tcyr`.
