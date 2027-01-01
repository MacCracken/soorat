# Bones that turn about one axis, beside the middle, take 20 times as long

**Status:** open
**Placement:** `src/animation.cyr`, `_sr_joint_round` and what it falls back to (`_sr_dd_joint_round`, `_sr_bn_world`).
**Discovered:** 2026-12-31, in ayatsuri's 0.6.0, when its sample person walked in a world of kiran.
**Severity:** Medium: all numbers are right, but a figure that walks straight on costs a game 1 ms in each frame.
**Affects:** soorat 2.4.1, and by the sources 2.1.0 as well.
**Needed by:** kiran and ayatsuri, for every figure whose legs and arms swing straight on.

## Summary

`SrSkeleton_compute_joint_matrices` works an entry out in f64 with a bound, and where that can't tell which f32 is the nearest, in longer numbers. An entry that is exactly 0 can never be told by the bound, unless the pattern of zeros says so beforehand. And one kind of entry is exactly 0 all the time: the sideways place of a bone that is 27 cm beside the middle and turns about X. It is 0.27 − 0.27, and neither is a zero.

So each such bone goes the whole way, through double-doubles to whole numbers, in every frame. Legs and arms of a figure that walks straight on are like that, and so is every figure at rest.

## Numbers

One joint, x ≠ 0, bound where it stands, the fastest of 50 calls, on a Ryzen 7 5800H with a load of about 30:

| Joint | Time |
|---|---|
| at x = 0, turned by 0.4 about X | 2.3 µs |
| at x = 0.27, turned the same way | **34 µs** |
| at x = 0.27, not turned at all | 29 µs |
| at x = 0.27, turned about (1, 0.3, 0.2) | 1.5 µs |

The person of ayatsuri's `docs/examples/models/person.cyr` has 21 bones. While it walks or runs, one call takes 1.07 ms in the mean and 4.3 ms at worst. All else of its frame, ayatsuri's fades and soorat's keys included, takes 0.02 ms.

## To reproduce

```cyrius ignore
var j: u8[112];
SrJoint_default(&j);
store64(&j, 0 - 1);
store32(&j + 72, f32_from(0.27));                          # its place,
store32(&j + 8 + 48, f32_from(-0.27));                     # and the way back from there
store32(&j + 84, f32_from(0.19866933079506122));           # turned by 0.4 about X
store32(&j + 96, f32_from(0.98006657784124163));
s.joints = &j;
s.joint_count = 1;
SrSkeleton_compute_joint_matrices(&s, &m);                 # m[12] is exactly 0
```

## What would do

To find out cheaply that an entry is exactly 0. For a row of the world transform that is (1, 0, 0, x) by its pattern of zeros, as for a chain of bones that all turn about X, the entry is the sum of a few f32 products, often of the ways alone. The exact sum of so few terms (`_sr_cr_sum_f32`, as `_sr_mul_mat4_once` has it since 2.1.2) decides it without whole numbers of any length. Where the double-double of an entry is exactly 0 and its own bound is, too, that would do as well.

## What ayatsuri does

Nothing. Its numbers have to be those of soorat, bit for bit.
