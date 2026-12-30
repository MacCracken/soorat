# Soorat Roadmap

> **Soorat** (Arabic/Urdu: صورت — form, image, appearance) — GPU rendering engine for the Kiran game engine and AGNOS ecosystem.

**Where it stands.** soorat 2.0 is the Cyrius port, released 2026-12-04 as 2.0.0; 2.0.1 is its first P(-1) audit and
the audit's repairs; 2.1.0 moved to cyrius 6.7.24 and to the dependencies that answered soorat's requests, retired the
stand-ins those had needed, and completed the `drm` surface; 2.1.1 repairs a read past the end of narrow glTF indices;
2.1.2 answers kiran's six issues, new functions among them. The Rust crate is frozen at 1.2.0 in `rust-old/`, the
functionality reference (ADR 0003). What is done lives in the CHANGELOG (Rust's 1.x releases, and 2.0.0's summary) and
in [port-log.md](port-log.md) (the port's milestones); this file holds open work only.

**How work lands** (CLAUDE.md's work loop): every change is tested against correctness (ADR 0003), passes the
cleanliness check on three targets, and gets a CHANGELOG entry. A behaviour that differs from 1.2.0 gets an ADR 0002
row. A gap in a dependency is filed upstream with soorat's numbers and tracked in the port plan's §10 ledger.

## 2.1.x — patch releases (fixes, no new API)

2.1.2 has new API (additions only), at the maintainer's request.

- [ ] **The shaders' GGX term.** `pbr.wgsl` and `pbr_skinned.wgsl` add 1e-7 to `PI * denom * denom`, which is not small
  beside it on a smooth surface: at normal incidence (N·H = 1) the highlight's peak is 4,858 times too low at roughness
  0.04, 4.2 times at 0.1 and 1.2 % at 0.2. The WGSL is 1.2.0's, verbatim by decision, so the repair needs the
  maintainer's word, and the lit ranges of the GPU tests move with it. `model.wgsl` (2.1.2) is soorat's own and adds
  nothing there, so until then the two pipelines' highlights differ on surfaces smoother than about 0.2.
- [ ] **The slow benches** (measured, not gated; `docs/benchmarks-rust-v-cyrius.md`). Exactness costs some of this.
  Each needs a profile before a fix. The factor over Rust is the record's, 2.0.1's run; the last number is what 2.1.0
  takes of 2.0.1's time, measured side by side on a busy machine:
  - `sprite/center_bounds` 113× (29 ns), 0.67;
  - `color/lerp` 79× (83 ns), 0.90;
  - `animation/compute_joints_64` 36× (41 µs), 0.53;
  - `shadow/cascade_splits_4` 23× (0.92 µs), 0.57;
  - `screenshot/encode_png_256` 19× (9.0 ms), 0.36 on sankoch's faster deflate; M8's profile had the other
    half in selah's row filter;
  - `animation/sample_rotation_64x32` 16× (55 µs), 0.61.
- [ ] **A recorded bench run of 2.1.x.** The machine was too busy for one when 2.1.0 was finished, and again for 2.1.2 (2.0.1's own code ran
  at 2.1 times its recorded times), so `bench-history.csv` ends with 2.0.1's. Run CLAUDE.md's *Benchmarks* steps when
  the machine is idle.
- [ ] **The corpus `sprite_grid` scene** stays pending until its texture-decode and blend bounds are decided (M9's
  decision; `examples/basic.rs`'s grid is checked under the 0.6 sRGB bound already).
- [ ] **Fuzz the untrusted-input parsers** (`*.fcyr`): glTF and its JSON, JSON (`serde`), text (UTF-8), image decode.
  The 2.0.1 audit's highs were all in this surface.

## 2.2.0 — next minor (new API)

- [ ] **`em_render`** (bijli, D7, ledger L16): the `em` feature. bijli ships its visualization surfaces since its 2.0.0,
  so nothing upstream holds it any more. Rust's 37 `em_render.rs` tests and 15 public items come with it.
- [ ] **Axis convention** for 2D science data, decided with `em_render`. Rust's EM `vector_field_to_arrows` maps sim
  y to world Y, while its field slices map sim y to world Z.
- [ ] **Per-draw slots for the mesh pipeline's other uniforms** (the 2.0.1 audit's L2). ADR 0002 #7's slots cover the
  camera, model included. The material, lights and shadow-pass uniforms are one buffer each, so draws recorded into
  one pass read their last write. The model pipeline (2.1.2) needs none for its materials, which have their numbers in a
  bind group each.

## 3.0 — the next major (changed signatures)

- [ ] **f32 results as `f32`** (ledger L8): the language returns them since cyrius 6.7.23; soorat's functions return the
  bits in an i64.
- [ ] **selah's public raw-RGBA encoder** (ledger L9; `selah_encode_rgba`, selah 1.1.0) in place of the vendored copies
  in `src/selah_enc.cyr`: every consumer of the `gpu` profile would then have to declare selah.

## 2.x — the feature backlog (demand-gated)

Carried from Rust 1.x's Sprints 4–8, without the items the port finished. Done in 2.0.0: per-draw model uniforms
(ADR 0002 #7), depth load/clear control (#8), CUBICSPLINE tangents (#13). Done in 2.0.1: the debug-draw buffer
reuse. Each item is new behaviour, checked against reference tests (plan §13).

**From 1.1.0's backlog** (plan §13):
- [ ] GGX-prefiltered environment mips (the mips are box-filtered now);
- [ ] cascade selection in `pbr.wgsl` and `model.wgsl` (`CascadeUniforms`, `ShadowAtlas` and `PointShadowMap` have no
  shader consumer);
- [ ] node-centred heatmaps (samples render as cells starting at the node, half a cell from the arrows);
- [ ] an SSAO normals pass (no pass writes the view-space normals SSAO reads).

**Performance:**
- [ ] depth pre-pass, reusing the shadow depth shader with the main camera;
- [ ] draw-call sorting (opaque front to back, transparent back to front, by material within groups);
- [ ] bind group caching;
- [ ] ring-buffered uniforms;
- [ ] pipeline warm-up, to avoid first-frame hitches;
- [ ] render-graph auto-profiling (GPU timestamps per pass, into mabda's profiler).

**Visual quality:**
- [ ] temporal anti-aliasing (jitter, motion vectors, history resolve);
- [ ] GTAO in place of the hemisphere-sampling SSAO;
- [ ] IBL in `pbr_skinned.wgsl` (no pipeline has that shader; bent meshes have image-based light in the model pipeline
  since 2.1.2);
- [ ] shader permutations (`pbr.wgsl`, `pbr_skinned.wgsl` and `model.wgsl` from one source; the last has bent and rigid
  meshes, image-based light for both, and shares its light functions' text with the first);
- [ ] an algebraic hash in SSAO in place of the sin-based one (banding on mobile GPUs).

**Scientific visualization** (joshua):
- [ ] perceptually uniform colour maps (viridis, inferno, magma, plasma, coolwarm) across the viz modules;
- [ ] volume rendering (3D textures, ray marching, transfer functions);
- [ ] picking (an ID pass read back under the cursor; salai and joshua);
- [ ] isosurfaces (marching cubes in a compute shader);
- [ ] streamlines and pathlines;
- [ ] annotation overlays (world-anchored labels through the text batch).

**GPU-driven and robustness** (kiran's scene scale):
- [ ] GPU frustum culling into indirect draws, and a Hi-Z occlusion pyramid;
- [ ] order-independent transparency (weighted blended);
- [ ] device-lost recovery;
- [ ] multi-skin animation targeting (channels map onto the first skin only).

**Advanced** (only on a consumer's request):
- [ ] screen-space reflections;
- [ ] volumetric fog;
- [ ] deferred shading;
- [ ] bindless and indirect rendering;
- [ ] a full render graph (resource lifetimes, transient textures, barriers);
- [ ] shader hot-reload;
- [ ] render-tier auto-selection;
- [ ] frame capture.

## Native backends

- [ ] **Render through mabda's native backends** (ledger L7): once mabda has a render-capable shader path (a WGSL
  front end, on its v5 roadmap), soorat's ten shaders move to it and leave the wgpu-on-AMD route. This is soorat's
  part of mabda's v5.1 retirement gate (plan §13).

## Downstream

- [ ] kiran, salai and joshua move to 2.0 ([migration-2.0.md](../guides/migration-2.0.md)).
- [ ] tanmatra's and kimiya's soorat integration modules, and a Cyrius jantu, can bind 2.0 (plan §13).

## Upstream-gated

Requests filed in the dependencies (the port plan's §10 ledger), each with soorat's numbers. 2.1.0 took what had shipped.
What is left:
- mabda: L7 (a shader path that renders on the native backends; *Native backends* above);
- a shared Wayland window and input library (L15), a project of its own. soorat needs none: the application owns the
  window;
- goonj and pravash: L20. Each has a prefixed `logging_init` and keeps the old name until a major version, so
  `acoustics` with `fluids` warns of a duplicate; soorat calls neither;
- agnodrm: L19. Its three names that sigil also defines go at its 2.0.0. A program that holds both defines
  `AGNODRM_PREFIXED_ONLY`.

## `rust-old/`

The frozen 1.2.0 crate stays until the maintainer says it goes (plan §13). It is the functionality reference, never
the oracle, and no test runs it. When it leaves, the corpus and its records stay frozen, and `validate.py` recomputes
every row without it.

## Future (post-2.x)

- [ ] meshlets and mesh shaders, once mabda supports them;
- [ ] a browser target, if Cyrius and mabda gain one;
- [ ] texture streaming and virtual textures.

## Dependency map

```
soorat 2.1 (Cyrius)
  ├── the Cyrius stdlib          alloc, freelist, ganita, sakshi, …                      [core]
  ├── mabda 4.5.4                GPU layer (wgpu-native; native AMD / NVIDIA)             [gpu]
  ├── chitra 1.4.2               image decode (PNG, JPEG, BMP, GIF)                       [gpu]
  ├── prakash 2.16.0             optics, spectral colour, the BRDF LUT's integration      [optics]
  ├── bayan                      JSON (serde) and glTF's JSON                             [serde, gltf]
  ├── impetus 2.1.0              collider debug wireframes                                [physics-debug]
  ├── goonj 2.4.0, hisab         acoustics (ray paths, pressure, modes, balloons)         [acoustics]
  ├── ushma 2.1.0                thermodynamics (grids, flux, networks, cycles)           [thermo]
  ├── pravash 2.1.0              fluids (particles, shallow water)                        [fluids]
  ├── ranga 2.5.0                pixel buffers                                            [ranga]
  ├── selah 1.1.0                screenshot annotate, redact, clipboard                   [screenshot]
  └── agnodrm 1.9.0              DRM queries                                              [drm]
```

Each optional dependency is a profile (`[lib.<feature>]` in `cyrius.cyml`), pinned by tag and commit in
`cyrius.lock`.

## Context for agents

Soorat is consumed by:
- **kiran**: game rendering (its renderer over soorat's pipelines);
- **salai**: the editor viewport (the `draw_into_pass` forms);
- **joshua**: scientific visualization.

Start at [handoff.md](handoff.md) and [state.md](state.md). The numbers: 66 source files in `src/`, 61 test files, 22
bench files, 19 GPU programs, 10 WGSL shaders, the correctness corpus in `tests/golden/` (over 25,000 rows).
