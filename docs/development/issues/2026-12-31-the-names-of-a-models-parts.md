# The names of a model's parts aren't handed out

**Status:** open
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
