# The names of a model's parts aren't handed out

**Status:** ✅ **RESOLVED** in 2.4.3 (2026-12-31). See Resolution at the end.
**Placement:** `src/gltf_scene.cyr` (`SrGltfModel`, beside `pieces`).
**Discovered:** 2026-12-31, when katachi's sample models were tried in kiran 2.0.0.
**Severity:** Low: nothing is wrong, something is missing.
**Affects:** soorat 2.1.2 to 2.4.1.
**Needed by:** kiran 2.4.0, for models whose parts a game moves. There is a way around it.

## Summary

Nodes of a glTF file have names, and nodes hang on each other. `SrGltfPiece` says which node it is on (`node`) and where that stands (`place`), but neither it nor `SrGltfModel` has the node's name, or the node that it hangs on.

katachi writes each part of a model as a node with its name, and puts it where the part turns: a wheel at its axle, with its vertices around it. What hangs on a part is its child. That is meant for a game that says "turn the wheel". Now the game has to know that the wheel is the node
with the number 8, which changes whenever the model is exported anew. And as `place` is already the product of all nodes above, it can't tell that hub and spokes go along with the wheel: they are nodes 9 to 19, and would stand still.

An example is `examples/handcart.cyml` in katachi: two wheels that hang on the cart, each with a hub and ten spokes that hang on it, and a lantern on a post.

```sh
cd ../katachi && CYRIUS_DCE=0 cyrius build programs/katachi.cyr build/katachi
build/katachi build examples/handcart.cyml build/handcart.glb
```

## What is done without it

A wheel is a model of its own, on an entity that hangs on the cart's. kiran's `KiranPiece` has no name either, for this reason.

## What would do

A list in `SrGltfModel`, at its end so that nobody's records move: for each node of the file `{ name; name_len; parent }`, by its number. The name as a clip has its own (`SrAnimationClip.name`), and nothing for a node without one; the parent's number, or -1 for a root. `SrGltfPiece.node` then leads to it,
and `SrGltfPiece` stays as it is.

[The names of bones](2026-12-31-the-names-of-bones.md) asks for the same of a skeleton's joints, which are nodes as well. With this list they would need only the number of each joint's node.

To turn a part, whoever draws also needs where a node stands on the one above it. That is `place` of both, or the file's own `translation`, `rotation` and `scale`, if handing these out is simpler.

The same name can come twice in a file, as two wheels may both be called "wheel". That is for whoever looks for it to settle.

## Resolution

2.4.3: `SrGltfModel` has `nodes` and `node_count` at its end. Node i, the number that `SrGltfPiece.node` has, is an
`SrGltfNode`:
- `name` and `name_len`: UTF-8 with a zero byte after it; 0 and 0 for a node without a name;
- `parent`: the node that it hangs on, or -1;
- `local` (16 f32): where it stands on that one, its matrix as the file has it or its T · R · S. This is more than
  `place` of both could say, as a part that only carries others has no shape, so no piece and no place.

Every node is there, also those outside the scene and those without a shape. `SrGltfPiece` and the fields before are as
they were, so whoever uses the record needs nothing but a build. The names and the list are the caller's memory and count
as work that a file's size limits: 88 bytes a node and its name.

To turn a part where it stands, turn the first three columns of its `local` about an axis as its parent sees it, and
leave the last, its place. For one of its own axes that is the same column of `local`, made 1 long:

```cyrius ignore
# `to` (16 f32): the local m of a part, turned by `turn` (a rotation about an axis as the parent sees it).
fn turned(m, turn, to) {
    sr_mul_mat4(turn, m, to);
    memcpy(to + 48, m + 48, 16);
    return to;
}

fn as_node(p): *SrGltfNode { return p; }

# Where node x stands: the product of the locals from its root down, with `now` in the place of node `part`'s.
fn world(g: *SrGltfModel, x, part, now, to) {
    memcpy(to, SR_IDENTITY_MAT4, 64);
    while (x >= 0) {
        var n: *SrGltfNode = as_node(g.nodes + x * sizeof(SrGltfNode));
        var m = g.nodes + x * sizeof(SrGltfNode) + offsetof(SrGltfNode, local);
        if (x == part) { m = now; }
        sr_mul_mat4(m, to, to);
        x = n.parent;
    }
    return to;
}
```

- **A turn from the other side**, after the `local`, goes round inside the part's scale: a wheel that is flat in one
  direction would keep its outline and only its surface would go round.
- **Pieces without a skin** whose node is the part or hangs on it stand at `world` of their node. The others keep `place`.
- **Skinned pieces** keep the identity as their place: their bones move them, not their node. When the part carries the
  skeleton, its `above` has to follow: for each joint, `world` of the node that its root joint hangs on.
- Each product rounds, so without a turn `world` can differ from `place` in the last digits, which is the exact product
  rounded once.
- Two nodes can be called "wheel", and one of them may be in no scene: it has no piece below it. A name can have a zero
  byte within, so compare `name_len` as well.
