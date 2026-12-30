# Without memory the exact way for bones crashes

**Status:** ✅ **RESOLVED** in 2.1.2 (2026-12-30). See Resolution at the end.
**Placement:** unpinned.
**Discovered:** 2026-12-30, a fuzzer in kiran (phase 8.1).
**Severity:** Medium: a crash, but only when memory runs out at that moment.
**Affects:** soorat 2.1.1 (tag `2.1.1`), `src/crsum.cyr` and what calls it.
**Needed by:** kiran 2.0.0. There is no stand-in: nobody outside can do anything about it (`UPSTREAM(L55)`).

## Summary

`SrSkeleton_compute_joint_matrices` says that it returns 0 when an allocation of its exact fallback fails. It does so for the first ones. Further in, `_sr_bn_one_minus`, `_sr_bn_twice` and others hand on what `_sr_bn_mul` and `_sr_bn_f64` have returned, and `_sr_bn_add(0, …)` reads address 0.

## To see it

Two bones, of which the second hangs on the first, both without a turn and of size 1. The first is at x = 1 and the second at x = 2^-24. 1 + 2^-24 lies in the middle between two f32s, so only the exact way settles it.

```
for (var k = 0; k < 12; k += 1) {
    fl_fail_after(k);
    var got = SrSkeleton_compute_joint_matrices(&s, &m);
    fl_fail_after(-1);
}
```

For k = 0, 1 and 2 it returns 0, and for 3 there is a segmentation fault (x86_64, cyrius 6.7.24).

## What would do

`_sr_bn_add` and `_sr_bn_mul` return 0 when one of their arguments is 0, and so does whatever reads a big. Then the callers can stay as they are, since they look at the last one. `_sr_bn_fail_in` is there to test it: a loop over every allocation, for `compute_joint_matrices`, `sr_world_transforms` and the sampling of clips.

## Resolution

**2.1.2.** Every operation on the exact numbers (`_sr_bn_*`, `src/crsum.cyr`) returns 0 when an operand is 0, so a
failure reaches the last step of a formula, which the callers test. `SrSkeleton_compute_joint_matrices` and
`sr_world_transforms` return 0 for a refusal at any allocation, as they say.

All other callers of these numbers were read for the same mistake. One had it: the decomposition of a glTF node's matrix
(`_sr_gl_dc_bigs`, `src/gltf.cyr`) gave up without marking that memory had run out, so `sr_load_gltf_animations` could
give a rotation with a 0 in it, or crash. It is `SR_ERR_MODEL` with "out of memory" now. The same function also wrote to
address 0 when the reader's memory ran out just before the first skeleton.

Tests: `tests/animation.tcyr` (`exact_paths_without_memory`) refuses each allocation in turn for the joint matrices, the
world transforms, a clip's sample and slerp's exact tier, and looks for blocks left behind; `tests/gltf.tcyr`
(`matrix_joints_without_memory`) does so for the decomposition. Without the repairs the first crashes and the second
fails.
