# The joints of a skinned mesh are checked once for each node that has it

**Status:** ✅ **RESOLVED** in 2.4.1 (2026-12-31). See Resolution at the end.
**Placement:** `src/gltf_check.cyr`, the loop over all nodes with a `skin` ("a joint index past its skin's joints").
**Discovered:** 2026-12-31, in the audit of kiran before 2.0.0.
**Severity:** Medium for a program that reads models from strangers: a small file takes seconds.
**Affects:** soorat 2.4.0.
**Needed by:** kiran, which reads the models that a level names.

## Summary

For each node with a skin, every joint index of each primitive of its mesh is held against the number of that skin's joints. A file can have thousands of nodes with the same mesh and skin: 2,000 nodes on 30,000 corners, a file of 1.4 MB, take 3.5 s.

## What kiran does

Nothing: the check is made before kiran sees the model.

## What would do

The largest joint index of each accessor, worked out once when it is first needed, and a comparison of that for each node.

## Resolution

**2.4.1.** As proposed: each accessor's largest component is worked out once, when it is first needed (`_sr_gc_max` in
`src/gltf_check.cyr`), and the largest of all of a mesh's joint indices is kept with the mesh (`_sr_gc_bends`). A node
compares only that with the number of its skin's joints, so a mesh of many primitives costs a node nothing either. The
file described above takes 43 ms in place of 7.0 s on a busy machine. Which files are refused, and with which reason, is
unchanged: sparse accessors, every `JOINTS_n`, accessors whose data is in another file, and a primitive without joints
that comes before or after an index that is too large.

The rest of the check had the same fault in eleven more places, most of them worse: 44 KB took 70 s in the comparison of
a skin's joints with the scenes, and 8 KB took 35 s in the morph targets. The CHANGELOG lists them (`[2.4.1]`).

**Left for a decision:** primitives that combine the same few accessors of joints and weights differently are each
checked (29 KB: 12 s), and a document may ask for 2^28 components (370 bytes: 10 s). To end that, files would have to be
refused that are read today (the roadmap's 2.4.x).

Tests: `tests/gltf.tcyr`, from `nothing_is_gone_through_twice` to `each_allocation_refused`; the first fails for all
twelve shapes with 2.4.0's check, given the same counter.
