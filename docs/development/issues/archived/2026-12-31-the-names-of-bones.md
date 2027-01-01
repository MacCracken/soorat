# The names of a skeleton's joints aren't handed out

**Status:** ✅ **RESOLVED** in 2.4.3 (2026-12-31). See Resolution at the end.
**Placement:** `src/gltf.cyr` (`_sr_gl_anims`) and `src/gltf_scene.cyr` (`SrGltfModel`).
**Discovered:** 2026-12-31, when ayatsuri began to make rigs from what soorat has loaded (its 0.6.0).
**Severity:** Low: nothing is wrong, something is missing.
**Affects:** soorat 2.1.0 to 2.4.1.
**Needed by:** ayatsuri 0.6.0 (its request R14), and kiran's figures through it. There is a way around it.

## Summary

Each joint of a skin is a node of the file, and nodes have names: "hips", "upper_arm.R". `SrSkeleton` and `SrGltfModel` have the joints without them, while a clip has its name (`SrAnimationClip.name`).

A game names a bone to say which part of a figure waves (`ayatsuri_over(&p, &wave, arm, 1.0)`), where a sword is held, or which bone a hit was on. Without names it has to know that the right arm is the joint with the number 7, which changes whenever the model is exported anew.

## What ayatsuri does

It calls the bones "joint 0", "joint 1" and so on, by their places in `joints`, and a game can give them other names.

## What would do

A list beside `above` in `SrGltfModel`: for each skeleton one of `{ name; name_len }` for each joint, in the order of its joints, the node's `name` as a clip has its own, and nothing for a node without one. `SrJoint` and `SrSkeleton` stay as they are, so nobody's records change.

The same name can come twice in a file, and glTF allows that. That is for whoever looks for it to settle.

## Resolution

2.4.3: `SrGltfModel` has every node of the file with its name (`nodes`, see
[the names of a model's parts](2026-12-31-the-names-of-a-models-parts.md)) and `joint_nodes`: for each skeleton an array of
i64, the number of each joint's node, in the order of its joints. So joint j of skeleton s is called
`nodes[joint_nodes[s][j]].name`, or nothing (0) when its node has no name. `SrJoint` and `SrSkeleton` are as they were.
It comes with `sr_load_gltf_model` alone; `sr_load_gltf_animations` gives what it gave.
