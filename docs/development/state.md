# soorat — Current State

> Refreshed every milestone. CLAUDE.md is preferences, process and procedures (durable); this file is
> **state** (volatile).

## Version

- **Rust 1.2.0** (tag `1.2.0`, `6625dc2`, released 2026-11-15) is the **final Rust release** and the functionality
  reference, frozen in `rust-old/`: never edited, and never deleted until the port is finished. The oracle is
  correctness (ADR 0003), not Rust's outputs.
- **The Cyrius port** shipped as **2.0.0** (2026-12-04). **2.0.1** is its first P(-1) audit and the repairs
  ([the audit](../audit/2026-12-04-2.0.1-audit.md), CHANGELOG `[2.0.1]`). `VERSION` is the single source;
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
2.0.0 goes without the `em` feature and `em_render` follows in 2.1.0; its 37 tests and 15 items are deferred in the
ledgers. A PE build with `--features thermo` alone re-resolves hisab to ushma's 3.4.1 pin (L11) and rewrites `lib/`,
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

- **Cyrius:** `6.7.18`, the `cyrius.cyml` `[package].cyrius` pin.
- **Rust:** none. Nothing builds or runs Rust (ADR 0003); `rust-old/rust-toolchain.toml` (1.100) is the frozen
  reference's own pin.

## Source

- **Rust reference:** `rust-old/`. 7,649 code lines in 44 modules, plus 9 WGSL shaders, 15,767 lines in all.
- **Cyrius:** the library is `[lib]` in `cyrius.cyml`, bundled as `dist/soorat.cyr` (`cyrius distlib --all`):
  `src/{error,log,mathx,crmath,tables_data,tables,math,layout,color,lights,lod,sprite,batch,text,ui,debug_geom}.cyr`
  and `src/{viz,primitives,terrain,animation,shadow_math,env_cpu,pbr_material,render_graph,acoustic,thermo,fluid}.cyr`.
  The profiles add `src/color_optics.cyr` and `src/pbr_optics.cyr` (`[lib.optics]`), `src/crmath_ext.cyr` and
  `src/acoustic_render.cyr` (`[lib.acoustics]`), `src/thermo_render.cyr` (`[lib.thermo]`), `src/fluid_render.cyr`
  (`[lib.fluids]`), `src/debug_collider.cyr` (`[lib.physics-debug]`), `src/json.cyr` (`[lib.serde]`), and `src/json.cyr` with `src/gltf.cyr` (`[lib.gltf]`). `src/layout.cyr` and
  `src/tables_data.cyr` are generated (`scripts/oracle/gen_layout.py`, `gen_tables.py`), and `src/crmath.cyr` and
  `src/crmath_ext.cyr` are vendored (`scripts/vendor_crmath.py`). `src/main.cyr` is still the scaffold's smoke program.
- **Port machinery (M0):**
  - `scripts/oracle/`: `validate.py` (the correctness reference, ADR 0003), `gen_layout.py` and `gen_tables.py`. The
    Rust generator that first recorded the corpus is deleted. `tests/golden/` holds 32 modules and 28,551 rows (`mesh` joined at M6, `post` at M8, `window` at M9),
    every one class A against the correct value and every header naming its reference, no side table, and the glTF
    fixtures in `tests/golden/gltf/`. Re-derived from correctness: `constants` (18, from its declarations), `math`
    (1,436 rows), `color` (3,439, 42 of them emitted), `lights` (1,077, 11 emitted), `tables` (5,259, 44 emitted),
    `color_optics` (1,762, 58 emitted), `sprite` (653, 15 emitted), `text` (492, 13 emitted), `debug` (163, 12
    emitted), `debug_collider` (60), `primitives` (35, 7 emitted), `viz` (654, 55 emitted), `terrain` (17, 7
    emitted), `animation` (1,844, 67 emitted), `pbr_material` (69), `env` (218, 21 emitted), `shadow` (7,027, 55
    emitted), `acoustic` (82, 1 emitted), `thermo` (24, 12 emitted), `fluid` (22, 14 emitted), `fluid_render` (169,
    26 emitted), `thermo_render` (309, 73 emitted), `acoustic_render` (875, 123 emitted), `pbr_optics` (132, 18
    emitted), `layout` (19, from WGSL's layout rules), `render_graph` (435, from its contract), `lod` (776, 6
    emitted), `json` (299, 2 emitted) and `gltf` (888 from the glTF 2.0 specification, 596 emitted): 1,278 emitted
    in all; `mesh` (142, all emitted) joined at M6;
  - `tests/parity.tcyr` with `parity_core.cyr`, `ulp.cyr` and the generated `layout_probe.cyr`: the replay;
  - `scripts/render_ref/`: the class-G scene definitions. The Rust renderer is deleted, and its renders in
    `tests/golden/render/` are not an oracle (ADR 0003);
  - `scripts/{surface_parity,rust_test_ledger,bench_record,doc_examples,upstream_ledger}.py`, in CI.

## Tests

- **Rust 1.2.0:** not built or run (ADR 0003). Its 502 tests are the functionality the Rust-test ledger tracks.
- **Cyrius:**
  - `cyrius test` and `cyrius test --bounds` pass with zero warnings: 56 test files, holding the 430 ported Rust
    tests, the port's own unit tests, the smoke test, and the five parity replays (core, features, acoustics, thermo,
    fluids). All 28,551 rows are class A against the correct value: 28,526 pass bit for bit, and 25 are pending (18
    bayan rows and 7 prakash rows) (2026-12-03, M9 part c);
  - `sh scripts/gpu_test.sh` (the dev box, at M8's close): sixteen GPU programs pass on the Radeon, on mabda's public
    API, with 539 assertions: sprite 76, post 71, lit 58, shadow 55, mesh 42, environment 38, particles 38, texture
    37, line 28, model 20, screenshot_selah 19, pbr 18, material 12, optics 12, ranga 8, screenshot 7. Every upload is
    read back, class G's analytic scenes are compared bit for bit, its lit, shadowed, IBL and post scenes lie within
    derived ranges, and the shadow pass's depths within WebGPU's biased depth. M9's surface glue has no GPU program
    yet: its end-to-end frame waits on L36;
  - `cyrius audit` exits 0; `cyrius distlib --check` is current (14 bundles: the core and 13 profiles, `screenshot`
    and `drm` the newest); `cyrius vet` is clean;
  - at M6's close, the five parity replays, every M6 CPU test file and tests/env_cpu.tcyr gave identical per-function
    results on x86_64 ELF, aarch64 (qemu) and x86_64 PE (wine) (port-parity §7.12; M5's close, §6.9).
- **Ledgers:**
  - surface: 912 public items, 768 ported (every M1–M9 item), 119 n/a, 25 deferred, `em_render`'s among them (D7)
    (`scripts/surface_parity.py`);
  - Rust tests: 502, 430 ported, 32 n/a, 40 deferred (`em_render`'s 37 among them, D7), none pending
    (`docs/development/rust-test-ledger.md`);
  - benches: all 35 Rust benches twinned, plus the extras (`docs/benchmarks-rust-v-cyrius.md`);
  - upstream: 36 rows (40 ids), 10 with a stand-in marked `UPSTREAM(Ln)` (`scripts/upstream_ledger.py`).

## Dependencies

Declared in `cyrius.cyml` today: the stdlib (`string`, `fmt`, `alloc`, `vec`, `str`, `syscalls`, `io`, `args`,
`math`, `ganita`, `tagged`, `result`, `freelist`, `sakshi`, `fnptr`; test: `assert`, `bench`, `overflow`, `bayan`),
prakash 2.15.2 (optional, `optics`), impetus 2.0.0 (optional, `physics-debug`), goonj 2.3.2 (optional, `acoustics`)
and ushma 2.0.0 (optional, `thermo`), both with hisab 3.5.0 (goonj declared first, D9), and pravash 2.0.1
(optional, `fluids`). The `serde` and `gltf` bundles need
bayan, which their consumers add to their own stdlib leaves. mabda 4.5.1 and chitra 1.4.1 (optional, `gpu`, since M6; mabda 4.5.1 since M9) are the `[lib.gpu]` profile's dependencies, which its sources include (mabda after `mmap`, `dynlib` and `sakshi`; ADR 0002 #63), and ranga 2.4.0 (optional, `ranga`) the `[lib.ranga]` profile's (#66). Each bundle's sidecar (`dist/*.deps`) names the stdlib leaves it needs. Each milestone adds its own; the full list and its order
are in the plan's §4 step 3.

**Open upstream requests** (ledger, plan §10):
- mabda: the native render path after 2.0 (L7, mabda v5.0); L2–L6, L12, L17 and L24 shipped in mabda 4.3.x;
- name clashes: hisab/ranga (L18), agnodrm/sigil (L19), goonj/pravash (L20);
- cyrius: f32 types (L8);
- selah: raw-RGBA encoders (L9);
- agnodrm: display queries (L10);
- ushma: the hisab pin (L11);
- pravash: the static data every including compile carries (L25);
- prakash: allocation-free `Rgb` results (L21);
- ganita: an fmod (L22); bayan: glTF verdicts that differ from serde_json's (L23);
- soorat's numbers added to the open ganita and cyrius issues (L1, L13);
- mabda: device limits (L28), single-channel render targets (L30), texture size and format accessors (L31); L36,
  L39 and L40 shipped in mabda 4.5.1;
- agnodrm: queries that leak onto the bump heap (L37), a core bundle that compiles only on Linux and AGNOS (L38);
- sigil (L33), cyrius (L34) and sankoch (L35): data points from the screenshot profile; selah's L32 shipped in 1.0.2.

## Consumers

kiran (rendering), salai (editor viewport), joshua (visualization): all still Rust, and they stay on soorat
1.2.0 until 2.0.0.

## Next

**M9 (integration) is complete (2026-12-03):** WindowConfig in the core, drm in `[lib.drm]` over agnodrm, the surface
glue on mabda 4.5.1's window surfaces, and the end-to-end frame: Rust's `basic.rs` grid checked offscreen and presented
to a Wayland window, and the example ported. Every public item and every Rust test through M9 is ported or accounted
for; nothing is pending. The corpus `sprite_grid` scene waits on two undecided bounds (sRGB decode, blend arithmetic).
Next is **M10**, the 2.0.0 release (plan §14). **The next
agent starts from [handoff.md](handoff.md).** The `ranga` and `screenshot` profiles cannot be combined with
`acoustics` or `thermo` until L18 lands, and `acoustics` with `fluids` warns on `logging_init` until L20 does.

**Performance items carried forward:** `mul_mat4` at about 120 ns (M4's shadow matrices call it). The correctly
rounded sRGB `pow` (200–285 ns a call) no longer runs per texel: M4 part b encodes faces by threshold search.
port-parity §2.2 has the numbers and the options.
