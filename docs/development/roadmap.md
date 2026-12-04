# Soorat Roadmap

> **Soorat** (Arabic/Urdu: صورت — form, image, appearance) — GPU rendering engine for the Kiran game engine and AGNOS ecosystem.

**Where it stands.** soorat 2.0 is the Cyrius port, released 2026-12-04 as 2.0.0; 2.0.1 is its first P(-1) audit
and the audit's repairs. The Rust crate is frozen at 1.2.0 in `rust-old/`, the functionality reference (ADR 0003).
What is done lives in the CHANGELOG (Rust's 1.x releases, and 2.0.0's summary) and in
[port-log.md](port-log.md) (the port's milestones); this file holds open work only.

**How work lands** (CLAUDE.md's work loop): every change is tested against correctness (ADR 0003), passes the
cleanliness check on three targets, and gets a CHANGELOG entry. A behaviour that differs from 1.2.0 gets an ADR 0002
row. A gap in a dependency is filed upstream with soorat's numbers and tracked in the port plan's §10 ledger.

## 2.0.x — patch releases (fixes, no new API)

- [x] **2.0.1: the P(-1) audit** ([2026-12-04-2.0.1-audit.md](../audit/2026-12-04-2.0.1-audit.md)): 22 findings fixed
  with regression tests, 1 filed upstream (mabda, L41). See the CHANGELOG.
- [ ] **Retire stand-ins as their upstream fixes ship.** Each is a patch: soorat's code switches to the dependency's
  API and its `UPSTREAM(Ln)` marker goes. The list is under *Upstream-gated* below.
- [ ] **The slow benches** (measured, not gated; `docs/benchmarks-rust-v-cyrius.md`). Exactness costs some of this.
  Each needs a profile before a fix:
  - `sprite/center_bounds` 115× Rust (29 ns);
  - `color/lerp` 81× (85 ns);
  - `animation/compute_joints_64` 38× (43 µs);
  - `shadow/cascade_splits_4` 25× (ganita's `pow`);
  - `screenshot/encode_png_256` 20× (selah's row filter and sankoch's deflate, L9 and L35);
  - `animation/sample_rotation_64x32` 17×.
- [ ] **The corpus `sprite_grid` scene** stays pending until its texture-decode and blend bounds are decided (M9's
  decision; `examples/basic.rs`'s grid is checked under the 0.6 sRGB bound already).
- [ ] **Fuzz the untrusted-input parsers** (`*.fcyr`): glTF and its JSON, JSON (`serde`), text (UTF-8), image decode.
  The 2.0.1 audit's highs were all in this surface.
- [x] **Bench process** (2.0.1, the maintainer's decision): CLAUDE.md's work loop runs `cyrius bench`, recorded by
  `scripts/bench_record.py`; `scripts/bench-history.sh`, which re-measured the Rust crate with `cargo`, is retired.

## 2.1.0 — next minor (new API)

- [ ] **`em_render`** (bijli, D7, ledger L16): the `em` feature, ported once bijli 2.0 ships its visualization
  surfaces. Rust's 37 `em_render.rs` tests are deferred to it.
- [ ] **Axis convention** for 2D science data, decided with `em_render`. Rust's EM `vector_field_to_arrows` maps sim
  y to world Y, while its field slices map sim y to world Z.
- [ ] **Per-draw slots for the mesh pipeline's other uniforms** (the 2.0.1 audit's L2). ADR 0002 #7's slots cover the
  camera, model included. The material, lights and shadow-pass uniforms are one buffer each, so draws recorded into
  one pass read their last write.

## 2.x — the feature backlog (demand-gated)

Carried from Rust 1.x's Sprints 4–8, without the items the port finished. Done in 2.0.0: per-draw model uniforms
(ADR 0002 #7), depth load/clear control (#8), CUBICSPLINE tangents (#13). Done in 2.0.1: the debug-draw buffer
reuse. Each item is new behaviour, checked against reference tests (plan §13).

**From 1.1.0's backlog** (plan §13):
- [ ] GGX-prefiltered environment mips (the mips are box-filtered now);
- [ ] cascade selection in `pbr.wgsl` (`CascadeUniforms`, `ShadowAtlas` and `PointShadowMap` have no shader consumer);
- [ ] node-centred heatmaps (samples render as cells starting at the node, half a cell from the arrows);
- [ ] an SSAO normals pass (no pass writes the view-space normals SSAO reads).

**Performance:**
- [ ] depth pre-pass, reusing the shadow depth shader with the main camera;
- [ ] draw-call sorting (opaque front to back, transparent back to front, by material within groups);
- [ ] bind group caching, after L41 (mabda's builders are never freed);
- [ ] ring-buffered uniforms;
- [ ] pipeline warm-up, to avoid first-frame hitches;
- [ ] render-graph auto-profiling (GPU timestamps per pass; mabda's profiler gaps are L24).

**Visual quality:**
- [ ] temporal anti-aliasing (jitter, motion vectors, history resolve);
- [ ] GTAO in place of the hemisphere-sampling SSAO;
- [ ] shader permutations (`pbr.wgsl` and `pbr_skinned.wgsl` from one source);
- [ ] IBL in `pbr_skinned.wgsl`;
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
  front end, on its v5 roadmap), soorat's nine shaders move to it and leave the wgpu-on-AMD route. This is soorat's
  part of mabda's v5.1 retirement gate (plan §13).

## Downstream

- [ ] kiran, salai and joshua move to 2.0 ([migration-2.0.md](../guides/migration-2.0.md)).
- [ ] tanmatra's and kimiya's soorat integration modules, and a Cyrius jantu, can bind 2.0 (plan §13).

## Upstream-gated

Requests filed in the dependencies (the port plan's §10 ledger), each with soorat's numbers. When one ships, soorat
takes it in a patch.

**Stand-ins in soorat's code** (an `UPSTREAM(Ln)` marker at each):

| Row | Project | When it ships, soorat… |
|---|---|---|
| L1 | ganita | drops its vendored correctly rounded `sin`, `cos`, `acos`, `exp` and `log10` (`src/crmath*.cyr`) |
| L8 | cyrius | returns f32 values and uses f32 `const`s, in place of bits and `var` constants |
| L9 | selah | encodes screenshots through selah's public encoders, in place of its vendored copies |
| L10 | agnodrm | answers the connector, mode and render-node queries of the full `drm` surface |
| L21 | prakash | calls the allocation-free colour conversions |
| L22 | ganita | uses ganita's f32 `fmod` for the animation time wrap |
| L28 | mabda | checks textures against the device's own limit, not 8192 |
| L30 | mabda | renders SSAO into R8 or R16Float |
| L31 | mabda | reads a render target's size from mabda, not from the caller |
| L38 | agnodrm | builds the `drm` profile off Linux |

**Open, with no soorat code waiting:**
- mabda: L7 (native shader path), L12 (pin tidy-up), L24 (profiler gaps), L41 (builders and records never freed: the
  2.0.1 audit's M2 and M3);
- cyrius: L13 (word copies), L14 (port doc clobbering), L29 (a feature naming its own dependency), L34 (stdin spawn on
  AGNOS);
- bayan: L23 (duplicate keys, integers above i64::MAX, nesting past 128: valid glTF soorat refuses);
- hisab or ranga: L18 (the `ranga` profile and `acoustics`/`thermo` can't share a compile);
- prakash: L26, L27 (rounding of the colour conversions);
- the rest: L11 (hisab pins), L15 (a shared Wayland library), L16 (bijli, above), L19 and L20 (name clashes), L25
  (pravash's static data), L35 (sankoch's deflate), L37 (agnodrm's heap).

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
soorat 2.0 (Cyrius)
  ├── the Cyrius stdlib          alloc, freelist, ganita, sakshi, …                      [core]
  ├── mabda 4.5.1                GPU layer (wgpu-native; native AMD / NVIDIA)             [gpu]
  ├── chitra 1.4.1               image decode (PNG, JPEG, BMP, GIF)                       [gpu]
  ├── prakash 2.15.2             optics, spectral colour, the BRDF LUT's integration      [optics]
  ├── bayan                      JSON (serde) and glTF's JSON                             [serde, gltf]
  ├── impetus 2.0.0              collider debug wireframes                                [physics-debug]
  ├── goonj 2.3.2, hisab         acoustics (ray paths, pressure, modes, balloons)         [acoustics]
  ├── ushma 2.0.0                thermodynamics (grids, flux, networks, cycles)           [thermo]
  ├── pravash 2.0.1              fluids (particles, shallow water)                        [fluids]
  ├── ranga 2.4.0                pixel buffers                                            [ranga]
  ├── selah 1.0.2                screenshot annotate, redact, clipboard                   [screenshot]
  └── agnodrm 1.8.1              DRM queries (Linux)                                      [drm]
```

Each optional dependency is a profile (`[lib.<feature>]` in `cyrius.cyml`), pinned by tag and commit in
`cyrius.lock`.

## Context for agents

Soorat is consumed by:
- **kiran**: game rendering (its renderer over soorat's pipelines);
- **salai**: the editor viewport (the `draw_into_pass` forms);
- **joshua**: scientific visualization.

Start at [handoff.md](handoff.md) and [state.md](state.md). The numbers: 66 modules in `src/`, 56 test files, 22
bench files, 18 GPU programs, 9 WGSL shaders, the correctness corpus in `tests/golden/` (over 25,000 rows).
