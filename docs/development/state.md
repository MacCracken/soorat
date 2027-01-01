# soorat — Current State

> Refreshed every milestone. CLAUDE.md is preferences, process and procedures (durable); this file is
> **state** (volatile).

## Version

- **Rust 1.2.0** (tag `1.2.0`, `6625dc2`, released 2026-11-15) is the **final Rust release** and the functionality
  reference, frozen in `rust-old/`: never edited, and never deleted until the port is finished. The oracle is
  correctness (ADR 0003), not Rust's outputs.
- **The Cyrius port** shipped as **2.0.0** (2026-12-04). **2.0.1** is its first P(-1) audit and the repairs
  ([the audit](../audit/2026-12-04-2.0.1-audit.md), CHANGELOG `[2.0.1]`). **2.1.0** (2026-12-26) is on cyrius 6.7.24 and
  takes what the dependencies shipped for soorat (CHANGELOG `[2.1.0]`). **2.1.1** (2026-12-29) repairs a read past the
  end of a glTF file's narrow indices (CHANGELOG `[2.1.1]`). **2.1.2** (2026-12-30) answers kiran's six issues: two
  repairs, and new functions beside what there was: a glTF file as a whole model, and the model pipeline (CHANGELOG
  `[2.1.2]`). **2.2.0** (2026-12-30) has colour grading in the last step, the `em` profile, slots for each of a mesh
  draw's uniforms, and the PBR shaders' highlights put right (CHANGELOG `[2.2.0]`). **2.3.0** (2026-12-30) has hair,
  meshes whose points change, passes of four samples, shadow cascades in the shaders, filtered environments and the
  normals for SSAO (CHANGELOG `[2.3.0]`). **2.4.0** (2026-12-30) has shadows of point and spot lights, surfaces that no
  longer shade themselves, draws in the right order or depths first, and the light of single hairs (CHANGELOG
  `[2.4.0]`). **2.4.1** (2026-12-31) has the glTF check go over nothing twice, where a small file could take minutes
  (CHANGELOG `[2.4.1]`). **2.4.2** (2026-12-31) limits what a glTF file may ask for by its size, and refuses one that
  asks for more (CHANGELOG `[2.4.2]`). **2.4.3** (2026-12-31) hands out a model's nodes: their names, what they hang on
  and where they stand there, and the node of each bone (CHANGELOG `[2.4.3]`). **2.5.0** (2026-12-31) takes KTX2 files as
  a material's pictures, and normals in BC5 (CHANGELOG `[2.5.0]`). **2.6.0** (2027-01-01) has a sky, temporal
  anti-aliasing, ambient occlusion by horizons, decals, ground of four materials, and clouds with depth and shadows
  (CHANGELOG `[2.6.0]`). `VERSION` is the single source;
  `cyrius.cyml` reads it through `${file:VERSION}`. Open work: [roadmap.md](roadmap.md).

## Port progress

Plan of record: [`soorat-port-plan.md`](soorat-port-plan.md). Measurements: [`port-parity.md`](port-parity.md).
Decisions: [ADR 0001](../adr/0001-cyrius-port-with-rust-oracle.md),
[ADR 0002](../adr/0002-port-api-divergences.md), [ADR 0003](../adr/0003-correctness-is-the-oracle.md).

| Step | Status |
|---|---|
| D1–D9 | ✅ decided 2026-11-15 |
| M0 step 0: freeze the oracle | ✅ 1.2.0 (the oracle hooks, damping and bloom fixes) |
| M0 step 1: probes P1–P11 | ✅ 2026-11-15, port-parity §1 |
| M0 step 2: `cyrius port` + repairs | ✅ 2026-11-15 (below) |
| M0 steps 3–8: manifest, golden generator, harness, render references, tooling, baselines | ✅ 2026-11-15: **M0 complete** |
| M1 parts a–c: error, log, math, mathx, layout, color (core), lights, lod | ✅ 2026-11-15 (below) |
| M1 part d: f16 and sRGB (`tables`) | ✅ 2026-11-15 (below) |
| M1 part b2: colour `optics` + serde (prakash, bayan) | ✅ 2026-11-15: **M1 complete** |
| M2 part a: sprite, batch | ✅ 2026-11-15 (below) |
| M2 part b: text, ui, debug geometry | ✅ 2026-11-15: **M2 complete** |
| M3 part a: primitives, viz, terrain | ✅ 2026-11-15 (below) |
| M3 part b: animation (no loader), crmath | ✅ 2026-11-15 (below) |
| M3 part c: the glTF loader (`gltf` profile) | ✅ 2026-11-15: **M3 complete** |
| M4 part a: shadow math | ✅ 2026-11-15 (below) |
| M4 part b: environment CPU, PBR material and LUT | ✅ 2026-11-15 (below) |
| M4 part c: the render graph (profiler and capabilities moved to M6) | ✅ 2026-11-15: **M4 complete** |
| M5 part a: acoustic types and line renderers (`acoustics`, goonj) | ✅ 2026-11-15 (below) |
| M5 part b: acoustic meshes (`acoustic_render` complete) | ✅ 2026-11-15 (below) |
| M5 part c: thermal renderers (`thermo`, ushma) | ✅ 2026-11-15 (below) |
| M5 part d: fluid renderers (`fluids`, pravash) | ✅ 2026-11-15 (below) |
| M5 close: the gate on three targets; `em_render` to 2.1.0 (D7) | ✅ 2026-11-15: **M5 complete**, the CPU track done |
| MB1–MB5 (mabda) | ✅ 2026-11-16 in mabda 4.3.0 and 4.3.1 |
| Part 0 (ADR 0003): the corpus re-derived from correctness | 0a ✅ (Rust out of the test path), 0b ✅ (`math`), 0c: `color`, `lights`, `tables`, `color_optics` ✅ 2026-11-18/19, `sprite` ✅ 2026-11-20, `text` and `debug` ✅ 2026-12-01 (M2 done), `primitives`, `viz` and `terrain` ✅ 2026-12-01 (M3 part a done), `animation` ✅ 2026-12-01 (M3 part b done), `pbr_material` and `env` ✅ 2026-12-01, `shadow` ✅ 2026-12-01 (point lights, atlas and defaults; directional matrices; splits: M4 part a done), M5's `acoustic`, `thermo` and `fluid` ✅ 2026-12-01, `fluid_render` ✅ 2026-12-01, `thermo_render` ✅ 2026-12-01, `acoustic_render`'s rays, pressure slices and portals ✅ 2026-12-01, its room modes, balloons and decay curves ✅ 2026-12-02 (`acoustic_render` class A throughout), `pbr_optics` ✅ 2026-12-02 (0c done); 0d ✅ 2026-12-02 (`tables_data` and the GPU layouts); 0e ✅ 2026-12-02 (`render_graph`, `lod`, `json`, and `gltf` against the glTF 2.0 specification; the port's verdicts and reading are the specification's, every `gltf` row passing but bayan's 12); 0f ✅ 2026-12-03 (`constants` from its declarations; every header names its reference; the generator-era wording retired): **Part 0 complete** |
| M6: the GPU core | ✅ 2026-12-03: **M6 complete**. mabda 4.5.0 optional behind `gpu` (ADR 0002 #63; probe P12, port-parity §1.25); class G's reference decided (ADR 0003 #7). Part a: compute, texture, chitra in `gpu`, the GPU harness, the `ranga` profile, `material`, all on mabda's @public API (§7.1–§7.5). Part b: the sprite, line and mesh pipelines, `shaders/` embedded, class G's analytic and lit scenes (§7.6–§7.10; #68–#72). The rest: errors, mabda's own types, capabilities, terrain, and the combined profiles `[lib.gpu-optics]` and `[lib.gpu-gltf]` with the BRDF LUT and the model (§7.11; #73–#75). Closed on three targets, with a NaN's sign fixed in `face_mip_chain` (§7.12; #48) |
| M7: shadows, IBL, PBR | ✅ 2026-12-03: **M7 complete**. Class G decided (ADR 0003 #7's M7 extension; skinning is the shader and its compile test); part a, shadow's GPU half (port-parity §8.1; ADR 0002 #76); part b, environment's GPU half (§8.2; #77); part c, the shadowed and IBL scenes, Rust's smoke tests, the skinned shader (§8.3; #78); closed on three targets (§8.4) |
| M8: post, particles, screenshots | ✅ 2026-12-03: **M8 complete**. Class G and the screenshot profile decided (ADR 0003 #7); part a, hdr and postprocess (port-parity §9.1; ADR 0002 #79); part b, ssao (§9.2; #80; L30 filed); part c, gpu_particles (§9.3; #81); part d, the screenshot core (§9.4; #82; L31 filed); part e, the `screenshot` profile (§9.5; #83): probe P33 found selah 1.0.1's bundle over the static-data advisory (L32, L33 filed), selah 1.0.2's core bundle fits (P35, §1.30), `src/screenshot_selah.cyr`, Rust's 3 tests; closed on three targets, every Rust bench twinned (§9.6) |
| M9: integration | ✅ 2026-12-03: **M9 complete**. The sRGB bound, mabda's Wayland client and the drm profile decided (ADR 0003 #7); part a, WindowConfig (port-parity §10.1; ADR 0002 #84); part b, drm (§10.2; #85; P36; L37, L38 filed); part c, the surface glue (§10.3; #86), then on mabda 4.5.1, which shipped L36, L39 and L40 (§10.4); part d, the end-to-end frame and the example (§10.5; #87; the example's grid checked offscreen and presented, 27 / 27 from Hyprland; ADR 0003 #7 corrected: the corpus `sprite_grid` pending); closed on three targets (§10.6) |
| M10: the 2.0.0 release | ✅ 2026-12-04: **M10 complete, 2.0.0 ready to tag.** Decided (CHANGELOG summary and port log, sprite_grid pending, doc examples, ADR 0002 #7 and #8 built); #7 and #8 built with class G; the docs, the migration guide, the CHANGELOG and VERSION 2.0.0; every test file identical on three targets; the gate, 18 GPU programs (591), the bench recorded (port-parity §11) |
| 2.0.1: the P(-1) audit and repairs | ✅ 2026-12-04. Four reviews; H1–H4, M1–M8, L1–L10 fixed with regression tests (the glTF bounds, decode leak, memory amplification and quadratic walks; size products; kept draw buffers; the decay curve's overflow; the portal's allocation failures; the rest); mabda's leaks filed (L41, ADR 0002 #88 new); the roadmap rewritten to open work |
| 2.1.2: kiran's six issues | ✅ 2026-12-30 ([archived](issues/archived/)). Tightly packed vertex bytes read, no crash without memory in the exact numbers, more than 64 shadow casters, `sr_load_gltf_model`, and `SrModelPipeline` (bones, five pictures, two-sided, cut-out; ADR 0002 #90) with class G by `gen_model.py`. New API in a patch release, at the maintainer's request |
| 2.2.0: colour grading, `em_render`, per-draw slots | ✅ 2026-12-30. kiran's grading issue ([archived](issues/archived/); ADR 0002 #91); `em_render` on bijli 2.1.0, everything on the ground (#12), so nothing of Rust 1.2.0 is deferred any more; #7's slots for lights, material and shadow pass; `pbr.wgsl`'s GGX term (#92); the corpus scene `sprite_grid` by Direct3D's bounds (ADR 0003 #7); fuzz harnesses; CI with a job per platform |
| 2.3.0: hair, changing meshes, and 1.1.0's backlog | ✅ 2026-12-30. tawami's two issues ([archived](issues/archived/); ADR 0002 #93, #95); cascades read by the shaders (#94), SSAO's normals (#96), GGX-filtered reflections and irradiance (#97), heat maps centred on their points (#98); mirrored models put right; the slow benches profiled; a recorded bench run |
| 2.4.0: shadows of lamps, drawing what is seen, single hairs | ✅ 2026-12-30. Tiles of a shadow atlas for every light (ADR 0002 #99); a Rust 1.2.0 defect put right, surfaces that shade themselves (#100); draw order, depths first and many slots with one write (#101); fibres after Marschner (#102); the actions of CI and release at their latest versions; the roadmap sorted by release; a recorded bench run |
| 2.4.1: small glTF files that took minutes | ✅ 2026-12-31. kiran's issue about skinned nodes ([archived](issues/archived/)) and eleven more of its kind in `src/gltf_check.cyr`: what is found out about an accessor, a mesh or a list is kept (ADR 0002 #62). The same files are taken and refused, with the same reasons |
| 2.4.2: a limit on what a glTF file may ask for | ✅ 2026-12-31, the maintainer's decision. 2^20 units of work and 64 for each byte, for the check and the loaders together (ADR 0002 #62, #90): about a second a megabyte at the worst. Of 480 models found and 259 packed again, none needs more than a quarter of what it may |
| 2.4.3: a model's nodes by name | ✅ 2026-12-31, katachi's and ayatsuri's requests ([archived](issues/archived/)); the maintainer's decision to have new functions in a patch release once more. `SrGltfModel.nodes` and `joint_nodes` (ADR 0002 #90) |
| 2.5.0: KTX2 pictures | ✅ 2026-12-31, hada's request for kiran ([archived](issues/archived/); ADR 0002 #103). `SrTexture_from_ktx2` with every level, normals of two channels in BC5, a card of paper for tests without one; the roadmap's releases from "skies" on are one later |
| 2.6.0: skies, pictures that hold still, decals, ground, clouds | ✅ 2027-01-01, the roadmap's section and kiran's three requests ([archived](issues/archived/); ADR 0002 #104–#109). `SrSkyPipeline`, `SrTaa`, `SrGtao`, `SrDecalPipeline`, `SrGroundPipeline` with `SrTextureLayers`, `SrClouds`. Two rounds of independent review. Ground in parts for near and far is left for 2.7.0 |
| 2.1.0: cyrius 6.7.24 and the upstream fixes | ✅ 2026-12-26. ganita's correctly rounded functions, prakash's allocation-free colours, mabda's R8 and R16F targets, limits and size queries, agnodrm's connector and render-node queries, bayan's options: each in place of its stand-in; the 25 pending golden rows replay; `sr_list_render_nodes` and `sr_list_connectors` are new; module state moved off the bump heap |

The milestone notes below are as they were written: a version, a count or a "waits on" is of that date.

**M1.** 13,793 golden rows over nine modules pass:
- the 1,436 `math` rows hold the correct value since ADR 0003 (Part 0b, 2026-11-18), all bit-identical; Rust 1.2.0
  was wrong on 1,149 of them (ADR 0002 #32);
- the 31 rows where glibc misrounds give the correctly rounded value: 28 spot-light `cosf` rows and 3 sRGB `powf`
  rows;
- the `optics` rows (their own harness) hold the correct value since ADR 0003 (Part 0c, 2026-11-19): 1,755 active
  rows pass and 7 wait on prakash (ADR 0002 #36, ledger L26 and L27). Rust 1.2.0 was wrong on 3 of the 1,704
  recorded rows, through prakash's green exponent.

Pending: 9 constants, until their modules arrive; 3 `json` rows bayan's tree can't read yet (ADR 0002 #19); 7
`color_optics` rows that wait on prakash (ADR 0002 #36).
`material` moved to M6: it owns a GPU texture and bind group. Measurements: `port-parity.md` §2.

**M2 part a.** `src/sprite.cyr` and `src/batch.cyr` (ADR 0002 #20): 653 `sprite` rows and 117 more `json` rows pass,
with 1 bayan row pending. The `sprite` rows hold the correct value since ADR 0003 (Part 0c, 2026-11-20). Rust 1.2.0
was wrong on 649 quad positions and 1 `center` row (ADR 0002 #37), and the port's quads are correctly rounded (probe
P16). 38 more Rust tests are ported. 9 bench twins: the batch loops are 4.9× Rust unrotated and 9.8× rotated, inside plan §11's 4–10× band. Measurements: `port-parity.md` §3.

**M2 part b.** `src/text.cyr`, `src/ui.cyr`, `src/debug_geom.cyr` and the `physics-debug` profile's
`src/debug_collider.cyr` (ADR 0002 #21, #22): 492 `text`, 163 `debug` and 60 `debug_collider` rows pass. All three hold
the correct value since ADR 0003 (Part 0c, 2026-12-01). Rust 1.2.0 was right on the 479 recorded `text` rows, though
its f32 placement is not right in general (#38). It was wrong on 36 of the circle, sphere and capsule rows and 17
collider rows, and its circles do not close (#39). All 113 M2 items, 69
tests and 16 benches are done, plus the extra `text/draw_text_40`.

**M3 part a.** `src/primitives.cyr`, `src/viz.cyr` and `src/terrain.cyr` (ADR 0002 #23): 706 golden rows pass, all
holding the correct value since ADR 0003 (Part 0c, 2026-12-01). Rust 1.2.0 was wrong on every sphere and cylinder row
(#40), on the normalizations' midpoints, overflowing ranges and its heatmaps (#41), and on most height fields and
terrains (#42). All 37 Rust tests are ported; the 4 bench twins run 5.1–8.4× Rust. `create_terrain_mesh` uploads to the GPU, so it moved to M6. Measurements: `port-parity.md` §4.

**M3 part b.** `src/animation.cyr` (ADR 0002 #24): all 1,844 golden rows hold the correct value since ADR 0003
(Part 0c, 2026-12-01; #43–#46), and `animation.e.tsv` is retired. The joint chains run in f64 with rigorous bounds,
then double-doubles, then exact dyadic numbers; slerp runs in f64 with bounds, then exact dyadics (its rational
branches) or arbitrary precision up to 1100 bits (plan §5); clip sampling wraps its time exactly (an f64 pair).
Before that, joint chains accumulated
in f64 (the 64-joint leaf: Rust's f32 is 183 ulp off). slerp's `acos` and `sin` are correctly rounded by
`src/crmath.cyr`, vendored from kimiya 2.0.1 by `scripts/vendor_crmath.py` (ledger L1). It costs every binary that
includes soorat 20.2 KB of tables, and 36.6 KB once slerp is reached. CUBICSPLINE plays back as the Hermite spline (#13).
19 of 21 Rust tests are ported (2 need the loader); the 4 twins run 11.3–15.3× Rust. Measurements:
`port-parity.md` §4.4–4.6.

**M3 part c.** `src/gltf.cyr`, the opt-in `gltf` profile on bayan (ADR 0002 #25). It mirrors gltf-json 1.4.1's schema
field by field. 292 golden rows over 146 fixtures:
- 266 identical to Rust 1.2.0;
- 1 correctly rounded (`float_stress`'s decimals);
- 25 named under ADR #14: 11 inputs that panic Rust, and bayan's 6 differences from serde_json, filed as L23.

Since Part 0e (ADR 0002 #62) the rows are the glTF 2.0 specification's, every invalid asset refused (the user's
decision): 888 rows over 444 fixtures (146 recorded, 298 from `scripts/oracle/gen_gltf.py`). The port's verdicts and
reading are the specification's (`src/gltf_check.cyr`, `src/gltf.cyr`), a matrix joint decomposed exactly: it passes
all 876 rows but the 12 that wait on bayan.

`validate.py` re-derives every accepted document. All 63 M3 Rust tests and 81 items are ported. Loading `rich.glb` takes
389 µs for both loaders, and the profile adds ~479 KB to a binary. Measurements: `port-parity.md` §4.8.

**M4 part a.** `src/shadow_math.cyr` (ADR 0002 #26): 6,972 golden rows pass, 1,539 of them class E. Rust's f32 matrices
and splits are up to 29 ulp from the f64-once values, and turn infinite or NaN where an intermediate overflows f32.
ganita's `pow` agreed with a correctly rounded one on every split. All 23 `shadow.rs` tests are ported. The twins run
5.1–5.9× Rust; the splits run 16.8×, held back by `pow` at 200 ns. Measurements: `port-parity.md` §5.

**M4 part b.** `src/env_cpu.cyr`, `src/pbr_material.cyr` and the `optics` profile's `src/pbr_optics.cyr` (ADR 0002 #27):
- **Corpus:** 380 golden rows pass.
- **The LUT is prakash 2.15.2's** (adopted after part b): its image-based-lighting remap changes 76 % of the bytes.
  The 49 LUTs that differ from Rust's are class R, against an independent evaluation (`pbr_optics.r.tsv`, read by
  the harness's new `.r.tsv` side table); all match. F0 stays prakash 1.2.0's formula. About 5 % slower.
- **sRGB encoding** uses encode thresholds in place of a `pow` per channel (identical bytes; a 128² mip chain 5.0 →
  1.4 ms).
- **Tests:** all 10 M4 tests of these modules are ported.

Measurements: `port-parity.md` §5.3.

**M4 part c.** `src/render_graph.cyr` (ADR 0002 #28): soorat's own, not over mabda's `rg_*`, which records GPU work
rather than ordering named passes. Rust's search is made iterative, with its scratch in the passes. 435 golden rows
pass, and `validate.py` re-derives each independently. All 10 `render_graph.rs` tests are ported, with four
Cyrius-only ones (a 3,000-pass chain, scratch reuse, copied names, freed memory). Ordering `forward_with_effects`
takes 327 ns. Measurements: `port-parity.md` §5.5.

**M4 close.** The profiler and capabilities moved to M6: Rust soorat re-exports mabda 1.0's types for both, and mabda
becomes a dependency at M6. mabda 4.2.0's profiler lacks pass timings and times an unbegun frame from clock zero,
filed as L24.

**M5 part a.** `src/acoustic.cyr` (in `[lib]`) and the new `acoustics` profile's `src/acoustic_render.cyr` on goonj
2.3.2 (ADR 0002 #29): the acoustic types, heat map, ray paths, portals and coupled decay curves. 637 golden rows pass;
the 556 renderer rows are class E, 410 of them accepted, all bit-identical to the f64 reference. The decay's exp and
log10 are correctly rounded, from kimiya through `src/crmath_ext.cyr` (33 KB, the profile only). Seven byte buffers
reserved 8 × their size (a bare top-level `var g[N]` is N slots); as `u8[N]` they save 38 KB of static data per
binary. 20 of 35 `acoustic_render.rs` tests are ported. Measurements: `port-parity.md` §6.

**M5 part b.** The acoustic meshes: pressure slices, room modes and directivity balloons, through viz's builders.
`acoustic_render` is 752 golden rows, 564 accepted E, all bit-identical. The balloon's gain lookup (an index) follows
Rust's f32 sequence: in f64, f32 π's nonzero sine at the bottom pole made neighbouring pole vertices break an azimuth
tie differently, and the pole failed Rust's own winding test. `src/crmath_ext.cyr` (renamed from part a's
`crmath_exp`) briefly held kimiya's correctly rounded `cos`, which part c moved to `src/crmath.cyr`. All 35
`acoustic_render.rs` tests are ported. Measurements: `port-parity.md` §6.3–6.4.

**M5 part c.** `src/thermo.cyr` (in `[lib]`) and the new `thermo` profile's `src/thermo_render.cyr` on ushma 2.0.0
(ADR 0002 #30): thermal grids, temperature profiles, cycle diagrams, networks and heat-flux arrows. ushma's types are
f64 on both sides, so the oracle feeds any f64. 248 golden rows pass, `thermo_render`'s 236 class E (189 accepted),
with their own replay: ushma brings 60 KB of static data to a test compile. `validate.py` now writes class-E rows as
fresh token lists, since an f32 overflow (a flux of 1e30) can change an output's length. ushma costs a binary
~712 KB. All 24 `thermo_render.rs` tests are ported. Measurements: `port-parity.md` §6.5–6.6.

**M5 part d.** `src/fluid.cyr` (in `[lib]`) and the new `fluids` profile's `src/fluid_render.cyr` on pravash 2.0.1
(ADR 0002 #31): particles as XZ quads or camera-facing billboards, and a shallow-water surface as a height-field
mesh. pravash's types are f64 on both sides. 151 golden rows pass, `fluid_render`'s 143 class E (117 accepted), with
their own replay: pravash brings 81.5 KB of static data, leaving that replay 3.2 KB under the 128 KiB advisory (L25,
filed with pravash). pravash costs a binary ~457 KB. All 15 `fluid_render.rs` tests are ported. Measurements:
`port-parity.md` §6.7–6.8.

**M5's close.** The five parity harnesses and the three renderer test files gave the same outcome for every row on
x86_64 ELF, aarch64 (qemu) and x86_64 PE (wine) (port-parity §6.9). D7 applied: bijli 2.0.0 has not shipped, so
2.0.0 goes without the `em` feature and `em_render` follows (2.2.0, roadmap); its 37 tests and 15 items are deferred
in the ledgers. A PE build with `--features thermo` alone re-resolves hisab to ushma's 3.4.1 pin (L11) and rewrites `lib/`,
so the cross-target builds use `--locked`.

**Optional features.**
- `optics` (prakash), `physics-debug` (impetus), `serde` (JSON on bayan) and `gltf` (the glTF loader, on bayan) are
  opt-in profiles: `dist/soorat-optics.cyr`, `dist/soorat-physics-debug.cyr`, `dist/soorat-serde.cyr` and
  `dist/soorat-gltf.cyr`. The core bundle is `dist/soorat.cyr`.
- serde and gltf are opt-in because including bayan costs a binary ~372 KB.
- The repository's tests use them all, so resolve with
  `cyrius deps --locked --features optics,physics-debug,acoustics,thermo,fluids`.

**Step 2's repairs.** `cyrius port` overwrote CLAUDE.md, the roadmap and both workflows, pinned
`version = "0.1.0"`, left `bench` out of `[test] stdlib`, and wrote undocumented stubs, all as cyrius issue
`2026-11-08-cyrius-port-clobbers-project-docs-and-omits-bench.md` says. The repairs:
- CLAUDE.md and the roadmap are restored;
- CI checks both the Cyrius tree and the `rust-old/` oracle (the `rust-old/` jobs left CI with ADR 0003);
- `release.yml` is the Cyrius one: it matches only `N.N.N` tags and no longer publishes to crates.io;
- `cyrius.cyml` reads `VERSION` and adds `bench` to `[test] stdlib`;
- the stubs are documented;
- the probes and helper scripts point at `rust-old/`.

## Toolchain

- **Cyrius:** `6.7.24`, the `cyrius.cyml` `[package].cyrius` pin.
- **Rust:** none. Nothing builds or runs Rust (ADR 0003); `rust-old/rust-toolchain.toml` (1.100) is the frozen
  reference's own pin.

## Source

- **Rust reference:** `rust-old/`. 7,649 code lines in 44 modules, plus 9 WGSL shaders, 15,767 lines in all.
- **Cyrius:** the library is `[lib]` in `cyrius.cyml` (36 modules), bundled as `dist/soorat.cyr`
  (`cyrius distlib --all`). Each `[lib.<profile>]` adds the files that need its dependency:
  [the overview](../architecture/overview.md) lists both. `src/layout.cyr` and `src/tables_data.cyr` are generated
  (`scripts/oracle/gen_layout.py`, `gen_tables.py`), and `src/selah_enc.cyr` is vendored
  (`scripts/vendor_selah_enc.py`). `src/main.cyr` is the smoke program.
- **Port machinery (M0):**
  - `scripts/oracle/`: `validate.py` (the correctness reference, ADR 0003), `gen_layout.py` and `gen_tables.py`. The
    Rust generator that first recorded the corpus is deleted. `tests/golden/` holds 34 modules and 29,490 rows (`mesh` joined at M6, `post` at M8, `window` at M9, `em` and
    `em_render` in 2.2.0),
    every one class A against the correct value and every header naming its reference, no side table, and the glTF
    fixtures in `tests/golden/gltf/`. Re-derived from correctness: `constants` (18, from its declarations), `math`
    (1,436 rows), `color` (3,439, 42 of them emitted), `lights` (1,077, 11 emitted), `tables` (5,259, 44 emitted),
    `color_optics` (1,762, 58 emitted), `sprite` (653, 15 emitted), `text` (492, 13 emitted), `debug` (163, 12
    emitted), `debug_collider` (60), `primitives` (35, 7 emitted), `viz` (654, 55 emitted), `terrain` (17, 7
    emitted), `animation` (1,844, 67 emitted), `pbr_material` (69), `env` (218, 21 emitted), `shadow` (7,027, 55
    emitted), `acoustic` (82, 1 emitted), `thermo` (24, 12 emitted), `fluid` (22, 14 emitted), `fluid_render` (169,
    26 emitted), `thermo_render` (309, 73 emitted), `acoustic_render` (879, 127 emitted), `pbr_optics` (132, 18
    emitted), `layout` (21, from WGSL's layout rules), `render_graph` (435, from its contract), `lod` (776, 6
    emitted), `json` (331, 34 emitted) and `gltf` (1,410 from the glTF 2.0 specification, 1,118 emitted); `mesh` (142, all
    emitted) joined at M6; `em` (21) and `em_render` (122) in 2.2.0, all emitted;
  - `tests/parity.tcyr` with `parity_core.cyr`, `ulp.cyr` and the generated `layout_probe.cyr`: the replay;
  - `scripts/render_ref/`: the class-G scene definitions. The Rust renderer is deleted, and its renders in
    `tests/golden/render/` are not an oracle (ADR 0003);
  - `scripts/{surface_parity,rust_test_ledger,bench_record,doc_examples,upstream_ledger}.py`, in CI.

## Tests

- **Rust 1.2.0:** not built or run (ADR 0003). Its 502 tests are the functionality the Rust-test ledger tracks.
- **Cyrius:**
  - `CYRIUS_DCE=1 cyrius test`, with `--bounds` and without, passes with zero warnings: 70 test files, holding the 470
    ported Rust tests, the port's own unit tests, the smoke test, and the six parity replays (core, features,
    acoustics, thermo, fluids, em). All 29,490 rows are class A against the correct value and pass bit for bit; none is
    pending (2026-12-30). `scripts/test_all.sh` runs them several at a time;
  - `cyrius fuzz --poison=ab`: five harnesses (glTF, KTX2, JSON, images, text) find nothing; 4.5 million inputs over three
    more seeds neither (2026-12-30), nor 2.1 million KTX2 files (2026-12-31);
  - `sh scripts/gpu_test.sh` (the dev box): thirty GPU programs pass on the Radeon, on mabda's public API, with
    3,077 assertions (2027-01-01; without a Wayland session `gpu_window` skips its end-to-end frame). Every upload is
    read back, class G's analytic scenes are compared bit for bit, its lit, shadowed, IBL and post scenes lie within
    derived ranges, and the shadow pass's depths within WebGPU's biased depth;
  - `cyrius audit` exits 0; `cyrius distlib --check` is current (15 bundles: the core and 14 profiles, `em` the newest); `cyrius vet` is clean;
  - all 70 test files pass on x86_64 Linux, aarch64 Linux (qemu) and x86_64 Windows (wine), the golden rows bit for bit
    on each (2027-01-01; `drm`'s kernel queries run on Linux only), here and, since 2.2.0, in CI, a job per platform.
- **Ledgers:**
  - surface: 912 public items, 793 ported, 119 n/a, none deferred (`scripts/surface_parity.py`);
  - Rust tests: 502, 470 ported, 32 n/a, none deferred or pending (`docs/development/rust-test-ledger.md`);
  - benches: all 35 Rust benches twinned, plus the extras (`docs/benchmarks-rust-v-cyrius.md`);
  - upstream: 38 rows (42 ids), 2 with a stand-in marked `UPSTREAM(Ln)` (`scripts/upstream_ledger.py`).

## Dependencies

Declared in `cyrius.cyml`, each with what it is for: the stdlib leaves, and the optional libraries, each behind its
feature: prakash 2.16.0 (`optics`), impetus 2.1.0 (`physics-debug`), goonj 2.4.0 (`acoustics`) and ushma 2.1.0
(`thermo`), both with hisab 3.6.0, pravash 2.1.0 (`fluids`), bijli 2.1.0 (`em`), mabda 4.5.4 and chitra 1.4.2 (`gpu`), ranga 2.5.0
(`ranga`), selah 1.1.0 (`screenshot`) and agnodrm 1.9.0 (`drm`). The `serde` and `gltf` bundles need bayan, which their
consumers add to their own stdlib leaves. Each bundle's sidecar (`dist/*.deps`) names the stdlib leaves it needs.

**Open upstream requests** (ledger, plan §10): mabda's native render path (L7, its v5.0) and timestamps in a pass (L42); a shared Wayland library (L15);
and two name clashes that end with the dependencies' next major versions, agnodrm/sigil (L19) and goonj/pravash (L20).
L8 (cyrius's f32 returns) and L9 (selah's public encoder) have shipped and wait for soorat's own next major.

## Consumers

kiran (rendering; its Cyrius port draws through soorat 2.1), salai (editor viewport; still Rust, on soorat 1.2) and
joshua (visualization).

## Next

The open work is in the [roadmap](roadmap.md). `acoustics` with `fluids` compiles with a warning, a duplicate
`logging_init`, until goonj or pravash drops its old name (L20); every other pair of features compiles clean.

**Performance items carried forward:** the slow benches were profiled for 2.3.0, and none has a part that stands out:
`animation/compute_joints_64` (23 µs) and `sample_rotation_64x32` (36 µs) spend their time on proofs that each result is
exact, `screenshot/encode_png_256` (3.3 ms) on the row filter of selah's vendored encoder (ledger L9).
`mul_mat4` at about 120 ns (M4's shadow matrices call it). The correctly
rounded sRGB `pow` (200–285 ns a call) no longer runs per texel: M4 part b encodes faces by threshold search.
port-parity §2.2 has the numbers and the options.
