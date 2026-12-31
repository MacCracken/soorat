# Soorat Roadmap

> **Soorat** (Arabic/Urdu: صورت — form, image, appearance) — GPU rendering engine for the Kiran game engine and AGNOS ecosystem.

**Where it stands.** soorat 2.0 is the Cyrius port, released 2026-12-04 as 2.0.0; 2.0.1 is its first P(-1) audit and
the audit's repairs; 2.1.0 moved to cyrius 6.7.24 and to the dependencies that answered soorat's requests, retired the
stand-ins those had needed, and completed the `drm` surface; 2.1.1 repairs a read past the end of narrow glTF indices;
2.1.2 answers kiran's six issues, new functions among them; 2.2.0 adds colour grading, the electromagnetic renderers
(with which every part of Rust 1.2.0 that is carried is ported) and slots for all of a mesh draw's uniforms, and puts the
PBR shaders' highlights right; 2.3.0 draws hair and meshes that change, at tawami's request, and does what was left of
Rust 1.1.0's backlog. The Rust crate is frozen at 1.2.0 in `rust-old/`, the
functionality reference (ADR 0003). What is done lives in the CHANGELOG (Rust's 1.x releases, and 2.0.0's summary) and
in [port-log.md](port-log.md) (the port's milestones); this file holds open work only.

**How work lands** (CLAUDE.md's work loop): every change is tested against correctness (ADR 0003), passes the
cleanliness check on three targets, and gets a CHANGELOG entry. A behaviour that differs from 1.2.0 gets an ADR 0002
row. A gap in a dependency is filed upstream with soorat's numbers and tracked in the port plan's §10 ledger.

## 2.3.x — patch releases (fixes, no new API)

Nothing is known to be wrong. The slow benches were profiled for 2.3.0, and none has a part that stands out:
- `animation/compute_joints_64` (23 µs) spreads over the local transforms, two products and the rounding of each joint,
  each with the proof that its result is exact; `sample_rotation_64x32` (36 µs) over the arc cosine and two sines of a
  slerp; `shadow/cascade_splits_4` (0.6 µs, once a frame) over ganita's power; `color/lerp` (13 ns a
  channel) is as short as its proof allows, and `sprite/center_bounds` (18 ns) is six calls of one or two operations.
- `screenshot/encode_png_256` (3.3 ms) spends 64 % in selah's row filter, whose copy soorat carries until 3.0 (below).
- `color_optics/from_temperature` went from 446 to 932 ns with prakash 2.16.0, which rounds it correctly now.
- The search did find `sample_translation_64x32`, a bench that wasn't there: 79 µs, and 12 since its fast path works.

## 3.0 — the next major (changed signatures)

- [ ] **f32 results as `f32`** (ledger L8): the language returns them since cyrius 6.7.23; soorat's functions return the
  bits in an i64.
- [ ] **selah's public raw-RGBA encoder** (ledger L9; `selah_encode_rgba`, selah 1.1.0) in place of the vendored copies
  in `src/selah_enc.cyr`: every consumer of the `gpu` profile would then have to declare selah.

## 2.x — the feature backlog (demand-gated)

Carried from Rust 1.x's Sprints 4–8, without the items the port finished. Done in 2.0.0: per-draw model uniforms
(ADR 0002 #7), depth load/clear control (#8), CUBICSPLINE tangents (#13). Done in 2.0.1: the debug-draw buffer
reuse. Each item is new behaviour, checked against reference tests (plan §13).

**Hair** (2.3.0 has Kajiya and Kay's light):
- [ ] Marschner and others' light ("Light Scattering from Human Hair Fibers", 2003), and the sky's shine on hair;
- [ ] the hairs between the strands made on the card (tawami's ADR 0040 says what that needs).

**Shadows:**
- [ ] `ShadowAtlas` and `PointShadowMap` have no shader that reads them (cascades have since 2.3.0).

**Performance:**
- [ ] depth pre-pass, reusing the shadow depth shader with the main camera;
- [ ] draw-call sorting (opaque front to back, transparent back to front, by material within groups);
- [ ] bind group caching;
- [ ] ring-buffered uniforms;
- [ ] pipeline warm-up, to avoid first-frame hitches;
- [ ] render-graph auto-profiling (GPU timestamps per pass, into mabda's profiler).

**Visual quality:**
- [ ] temporal anti-aliasing (jitter, motion vectors, history resolve), which would take the grain from thin hair drawn
  with one sample;
- [ ] GTAO in place of the hemisphere-sampling SSAO;
- [ ] IBL in `pbr_skinned.wgsl` (no pipeline has that shader; bent meshes have image-based light in the model pipeline
  since 2.1.2);
- [ ] shader permutations (`pbr.wgsl`, `pbr_skinned.wgsl`, `model.wgsl` and `hair.wgsl` from one source; what they share
  is one text in each, which `gen_layout.py` compares);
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
  front end, on its v5 roadmap), soorat's twelve shaders move to it and leave the wgpu-on-AMD route. This is soorat's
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
soorat 2.3 (Cyrius)
  ├── the Cyrius stdlib          alloc, freelist, ganita, sakshi, …                      [core]
  ├── mabda 4.5.4                GPU layer (wgpu-native; native AMD / NVIDIA)             [gpu]
  ├── chitra 1.4.2               image decode (PNG, JPEG, BMP, GIF)                       [gpu]
  ├── prakash 2.16.0             optics, spectral colour, the BRDF LUT's integration      [optics]
  ├── bayan                      JSON (serde) and glTF's JSON                             [serde, gltf]
  ├── impetus 2.1.0              collider debug wireframes                                [physics-debug]
  ├── goonj 2.4.0, hisab         acoustics (ray paths, pressure, modes, balloons)         [acoustics]
  ├── ushma 2.1.0                thermodynamics (grids, flux, networks, cycles)           [thermo]
  ├── pravash 2.1.0              fluids (particles, shallow water)                        [fluids]
  ├── bijli 2.1.0                electromagnetism (slices, lines, charges, patterns)      [em]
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

Start at [handoff.md](handoff.md) and [state.md](state.md). The numbers: 71 source files in `src/`, 65 test files,
23 bench files, 20 GPU programs, 12 WGSL shaders, the correctness corpus in `tests/golden/` (over 29,000 rows).
