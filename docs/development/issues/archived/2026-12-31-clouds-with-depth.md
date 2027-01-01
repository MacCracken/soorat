# Clouds with depth

**Status:** ✅ **RESOLVED** in 2.6.0 (2027-01-01). See Resolution at the end.
**Placement:** 2.9.0, Volumes. kiran asks for this part of it to come first.
**Discovered:** 2026-12-31, from kiran. The maintainer decided the same day that volumetric clouds get no library of their own; this is
soorat's part.
**Severity:** Low: nothing is wrong, and nothing waits for it today.
**Affects:** soorat 2.5.0.
**Needed by:** kiran 2.8.0, for the sky and for weather that one sees.

## Summary

Clouds seen from the ground, drifting with the wind, lit by the sun, and with shadows on the land. Flying through them comes later, when a
game needs it: it takes finer detail and more memory.

## What comes from elsewhere

| What | From | Today |
|---|---|---|
| Where clouds are, how thick and how dense | badal | the map of the cover is there; tops and density are filed there |
| Noise for their edges, as a texture in space | hisab | soft noise is there; cell noise, and a period, are filed there |
| Scattering, dimming with depth, the colours of sun and sky | prakash | there |
| 3D textures | mabda | filed there. Slices of a 2D array can stand in, with two reads in place of one |
| Cover, wind and the sun's direction of a level | kiran | there |

## What would do

1. **A pass that draws clouds** from a map of the cover, a base, a top, a wind, the sun, and a noise texture, all handed in. It stops at
   what is nearer, by the depth of the scene.
2. **Fewer pixels, refined over frames**: a quarter or a half of the resolution, with the history that 2.6.0's temporal anti-aliasing
   brings. So it is best built after 2.6.0.
3. **Shadows on the land** from the same density. kiran works out on the processor how much sun a place gets, so both have to take badal's
   formula and not one of the shader's own.
4. **A bound on its time**: a number of steps for each ray that the caller sets, and a row in the benchmarks.

Guerrilla reports about 2 ms a frame for its clouds, and a paper on faster ones (arXiv 1609.05344) 298 ms for a plain version at full
resolution. Both are from excerpts, on other hardware, and no promise for this.

## Resolution

2.6.0 has all four: `SrClouds`, `SrCloudUniforms` and `SrCloudNoise` (`src/clouds.cyr`, `shaders/clouds.wgsl`); ADR 0002 #109.

1. **A pass that draws clouds** from a map of the cover (a texture, from red), a base and a top, one of five shapes, a wind,
   the sun and the sky's light, and a noise, all handed in. It stops at what is nearer.
2. **Fewer pixels, refined over frames**: a half or a quarter of the width and height, as the caller says, with a history
   of its own. It doesn't need `SrTaa`, and goes with it.
3. **Shadows on the land** from the same density: `SrModelPipeline_update_clouds` and `SrHairPipeline_update_clouds`. Both
   take badal 2.3.0's formula ("Clouds as Bodies" in its mathematics), and the tests hold them against it in f64, so a
   game that works out on the processor how much sun a place gets comes to the same.
4. **A bound on its time**: the steps of a ray are a number that the caller sets, and the
   [benchmark record](../../../benchmarks-rust-v-cyrius.md) has 32 and 64.

**The noise** is bytes, a cube of them that repeats, in slices of a 2D array with two reads in place of one, as mabda has
no 3D textures. soorat depends on neither badal nor hisab.

**Left for later:** flying through clouds, as said above. From inside a cloud the picture is right but coarse.

**Tested** in tests/gpu_clouds.cyr: how dark and how bright a cloud is along a ray, against badal's formula and closed
integrals, and the shadow on the ground against the same.
