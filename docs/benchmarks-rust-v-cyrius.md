# Benchmarks: Rust 1.2.0 vs Cyrius

> **Generated** by `python3 -I -B scripts/bench_record.py .`; `--check` gates it (port plan §4 step 7, §7).
> Speed is measured, not gated (port plan §0.1, §11): a slow row is a finding to file with its numbers.

**Rust column:** `rust-old/bench-history.csv`, run `2026-11-15T21:19:13Z` at `7f3213a`: the 1.2.0 release run (plan §4 step 8), criterion medians.

**Cyrius column:** `bench-history.csv` at the repository root (`timestamp,commit,branch,benchmark,estimate_ns`, as the Rust history), its latest run: `2026-12-31T01:23:53Z` at `67ff639`, `cyrius bench` means. `scripts/bench_record.py . --append <cyrius bench log>` adds a run.

**35 Rust benches:** 35 twinned, 0 not applicable, 0 pending, 0 missing. Milestones done (plan §14): M0, M1, M2, M3, M4, M5, M6, M7, M8, M9, M10.

| Rust bench | Milestone | Rust 1.2.0 | Cyrius twin | Cyrius | Cyrius / Rust |
|---|---|---:|---|---:|---:|
| `color/from_hex` | M1 | 1.36 ns | `color/from_hex` | 12.89 ns | 9.47× |
| `color/from_rgba8` | M1 | 3.30 ns | `color/from_rgba8` | 10.48 ns | 3.18× |
| `color/lerp` | M1 | 1.05 ns | `color/lerp` | 52.59 ns | 49.9× |
| `color/luminance` | M1 | 0.76 ns | `color/luminance` | 15.49 ns | 20.4× |
| `color/to_array` | M1 | 0.52 ns | `color/to_array` | 2.78 ns | 5.37× |
| `sprite/create` | M2 | 2.39 ns | `sprite/create` | 23.71 ns | 9.94× |
| `sprite/create_full_builder` | M2 | 3.54 ns | `sprite/create_full_builder` | 27.03 ns | 7.64× |
| `sprite/center_bounds` | M2 | 0.25 ns | `sprite/center_bounds` | 18.26 ns | 71.9× |
| `sprite/batch_push_100` | M2 | 836.95 ns | `sprite/batch_push_100` | 3.21 µs | 3.84× |
| `sprite/batch_push_100_prealloc` | M2 | 841.34 ns | `sprite/batch_push_100_prealloc` | 3.33 µs | 3.95× |
| `sprite/batch_sort_100` | M2 | 73.57 ns | `sprite/batch_sort_100` | 139.00 ns | 1.89× |
| `sprite/batch_push_1000` | M2 | 8.31 µs | `sprite/batch_push_1000` | 32.33 µs | 3.89× |
| `sprite/batch_sort_1000` | M2 | 565.87 ns | `sprite/batch_sort_1000` | 1.38 µs | 2.44× |
| `vertex/bytemuck_cast_100` | M1 | 0.77 ns | `vertex/byte_view_100` | 0.89 ns | 1.15× |
| `vertex/quad_generation_100` | M2 | 633.72 ns | `vertex/quad_generation_100` | 3.82 µs | 6.02× |
| `pipeline/batch_to_vertices_100` | M2 | 1.19 µs | `pipeline/batch_to_vertices_100` | 2.92 µs | 2.45× |
| `pipeline/batch_to_vertices_1000` | M2 | 11.90 µs | `pipeline/batch_to_vertices_1000` | 30.97 µs | 2.60× |
| `pipeline/batch_to_vertices_rotated_100` | M2 | 1.75 µs | `pipeline/batch_to_vertices_rotated_100` | 12.27 µs | 7.01× |
| `pipeline/batch_to_vertices_into_1000` | M2 | 11.97 µs | `pipeline/batch_to_vertices_into_1000` | 30.35 µs | 2.53× |
| `debug_draw/wire_box_100` | M2 | 3.01 µs | `debug_draw/wire_box_100` | 17.42 µs | 5.79× |
| `debug_draw/wire_sphere_100` | M2 | 24.16 µs | `debug_draw/wire_sphere_100` | 140.23 µs | 5.80× |
| `debug_draw/grid_10x10` | M2 | 83.16 ns | `debug_draw/grid_10x10` | 607.00 ns | 7.30× |
| `terrain/generate_32x32` | M3 | 12.51 µs | `terrain/generate_32x32` | 71.56 µs | 5.72× |
| `terrain/generate_64x64` | M3 | 48.08 µs | `terrain/generate_64x64` | 274.99 µs | 5.72× |
| `terrain/generate_256x256` | M3 | 733.85 µs | `terrain/generate_256x256` | 4.68 ms | 6.38× |
| `animation/compute_joints_16` | M3 | 282.74 ns | `animation/compute_joints_16` | 5.75 µs | 20.3× |
| `animation/compute_joints_64` | M3 | 1.15 µs | `animation/compute_joints_64` | 23.02 µs | 20.0× |
| `animation/compute_joints_64_unsorted` | M3 | 1.55 µs | `animation/compute_joints_64_unsorted` | 23.74 µs | 15.3× |
| `animation/sample_rotation_64x32` | M3 | 3.42 µs | `animation/sample_rotation_64x32` | 36.11 µs | 10.6× |
| `primitives/sphere_32x16` | M3 | 5.84 µs | `primitives/sphere_32x16` | 23.87 µs | 4.09× |
| `screenshot/encode_png_256` | M8 | 461.65 µs | `screenshot/encode_png_256` | 3.28 ms | 7.10× |
| `shadow/directional_matrix` | M4 | 20.86 ns | `shadow/directional_matrix` | 141.00 ns | 6.76× |
| `shadow/directional_matrix_centered` | M4 | 21.53 ns | `shadow/directional_matrix_centered` | 146.00 ns | 6.78× |
| `shadow/cascade_splits_4` | M4 | 40.54 ns | `shadow/cascade_splits_4` | 598.00 ns | 14.8× |
| `shadow/point_shadow_6_faces` | M4 | 213.44 ns | `shadow/point_shadow_6_faces` | 808.00 ns | 3.79× |

## Cyrius-only benches

| Cyrius bench | What it measures | Cyrius |
|---|---|---:|
| `acoustic/balloon_32x64` | M5 (`acoustics`): a 32 × 64 directivity balloon (2,145 vertices, correctly rounded trig); no Rust bench | 967.99 µs |
| `acoustic/coupled_decay_100` | M5 (`acoustics`): the default 100-step coupled decay curve (correctly rounded exp and log10); no Rust bench | 39.42 µs |
| `acoustic/mode_pattern_32x32` | M5 (`acoustics`): a 32 × 32 goonj room-mode pattern as a height-field mesh; no Rust bench | 124.60 µs |
| `acoustic/portal` | M5 (`acoustics`): one goonj portal drawn as 7 lines; no Rust bench | 428.00 ns |
| `acoustic/pressure_slice_32x32` | M5 (`acoustics`): a 32 × 32 slice of a goonj pressure map as a heat-map mesh; no Rust bench | 130.82 µs |
| `acoustic/ray_paths_64x8` | M5 (`acoustics`): 64 goonj ray paths of 8 bounces each, drawn as 512 lines; no Rust bench | 85.48 µs |
| `animation/sample_translation_64x32` | 2.3.0: 64 joints moved by 32 keys each, sampled once (rotations have Rust's bench); no Rust bench | — |
| `color_optics/from_prakash` | M1 (`optics`): a prakash Rgb clamped and narrowed to a Color; no Rust bench | 13.35 ns |
| `color_optics/from_temperature` | M1 (`optics`): a blackbody colour through prakash's fit; no Rust bench | 932.00 ns |
| `color_optics/from_wavelength` | M1 (`optics`): a spectral colour through prakash; no Rust bench | 35.64 ns |
| `em/arrows_8x8x8` | 2.2.0 (`em`): an 8 × 8 × 8 bijli vector field as arrows (4 lines each); no Rust bench | 255.09 µs |
| `em/lines_20x50` | 2.2.0 (`em`): 20 field lines of 50 points; no Rust bench | 60.17 µs |
| `em/pattern_32x64` | 2.2.0 (`em`): a radiation pattern of 36 angles as a 32 × 64 balloon; no Rust bench | 327.09 µs |
| `em/slice_32x32` | 2.2.0 (`em`): a 32 × 32 bijli field slice as a heat-map mesh; no Rust bench | 127.50 µs |
| `env/face_mip_chain_128_srgb` | M4: a 128 × 128 sRGB face's CPU mip chain (decode, 7 box filters, encodes); no Rust bench | 1.17 ms |
| `fluid/particles_billboards_1000` | M5 (`fluids`): 1,000 pravash particles as camera-facing billboards; no Rust bench | 241.66 µs |
| `fluid/particles_quads_1000` | M5 (`fluids`): 1,000 pravash particles as velocity-coloured XZ quads; no Rust bench | 174.56 µs |
| `fluid/shallow_water_64x64` | M5 (`fluids`): a 64 × 64 pravash shallow-water surface as a height-field mesh; no Rust bench | 270.98 µs |
| `gltf/decompose_matrix_joints` | M3: spec_matrix_joints.glb's ten node matrices decomposed, each output exact and rounded once (Part 0e); no Rust bench | 2.42 µs |
| `gltf/decompose_near_tie` | M3: one node matrix whose q_x lies beside an f32 midpoint, decomposed through the exact path (signs in Q(√A0, √A1, √A2)); no Rust bench | 69.06 µs |
| `gltf/flat_normal_1000` | M3: the implicit flat normals of 1,000 random triangles, each component its exact value rounded once (Part 0e); no Rust bench (Rust wrote (0, 1, 0)) | 229.04 µs |
| `gltf/flat_normal_near_tie` | M3: one flat normal whose component lies beside an f32 midpoint, so it takes the exact path (crsum's exact sign); no Rust bench | 5.85 µs |
| `gltf/load_model_spec_ok` | 2.1.2: sr_load_gltf_model on spec_ok.glb: the two loaders' results from one reading of it, with its pieces, places and materials; no Rust bench | 76.24 µs |
| `gltf/load_spec_float_stress` | M3: both glTF loaders on spec_float_stress.glb (151 KB of JSON, 400 joints), spec checks included (Part 0e); no Rust bench | 6.24 ms |
| `gltf/load_spec_ok` | M3: both glTF loaders on spec_ok.glb (2.2 KB of JSON, every object type), spec checks included (Part 0e); no Rust bench | 136.18 µs |
| `json/color_from_json` | M1: a serde_json Color document, read (bayan's value tree); no Rust bench | 1.56 µs |
| `json/color_to_json` | M1: Color's serde document, written (each f32's shortest digits since 2.1.0); no Rust bench | 799.00 ns |
| `lod/select_from_positions_1000` | M1: a 4-level chain, 1,000 objects selected from their positions (the exact squared distance); no Rust bench | 26.77 µs |
| `math/compose_trs` | M1: `compose_trs` in f64, rounded once; no Rust bench (animation's joint chains call it, M3) | 97.11 ns |
| `math/look_at` | M1: `look_at` in f64, rounded once; no Rust bench (`shadow/directional_matrix` calls it, M4) | 64.61 ns |
| `math/mul_mat4` | M1: `mul_mat4` in f64, rounded once (D4 rule b); no Rust bench (`shadow/*` call it, M4) | 76.29 ns |
| `math/normal_to_basis` | M1: `normal_to_basis` in f64, rounded once; no Rust bench (acoustic and em call it, M5) | 58.67 ns |
| `math/normalize3` | M1: `normalize3` in f64, rounded once; no Rust bench | 10.50 ns |
| `math/perspective_90` | M1: `perspective_90` in f64, rounded once; no Rust bench (`shadow/point_shadow_6_faces`, M4) | 22.52 ns |
| `mesh/set_model_1000` | M6: 1,000 compose_trs models through CameraUniforms::set_model (the normal matrix exactly rounded); no Rust bench | 240.34 µs |
| `noop` | the scaffold's harness check: an empty call, i.e. loop and call overhead (tests/soorat.bcyr) | 1.30 ns |
| `pbr/brdf_lut_32x32_256` | M4 (`optics`): a 32 × 32 BRDF LUT at 256 samples a texel (prakash's integration); no Rust bench | 40.09 ms |
| `pbr/from_ior_256` | M4 (`optics`): 256 materials from an index of refraction, 1 to 4 (F0 at its correct f64, narrowed); no Rust bench | 4.87 µs |
| `render_graph/build_forward_with_effects` | M4: `forward_with_effects` built (7 passes, 8 dependencies) and dropped; no Rust bench | 1.12 µs |
| `render_graph/order_forward_with_effects` | M4: `execution_order` of `forward_with_effects` (7 passes); no Rust bench | 174.00 ns |
| `tables/f16_to_f32` | M1: binary16 → binary32 (bit manipulation); no Rust bench (environment's HDR faces, M4) | 3.20 ns |
| `tables/f32_to_f16` | M1: binary32 → binary16, ties to even; no Rust bench (environment's HDR faces, M4) | 6.04 ns |
| `tables/linear_to_srgb` | M1: sRGB encode, f32 with a correctly rounded pow; no Rust bench (environment, M4) | 141.00 ns |
| `tables/srgb8_decode` | M1: a decode-table lookup (the generated table); no Rust bench (environment, M4) | 2.04 ns |
| `tables/srgb_to_linear` | M1: sRGB decode, f32 with a correctly rounded pow; no Rust bench (environment, M4) | 135.00 ns |
| `text/draw_text_40` | M2: a 40-character line as glyph sprites, each position and size correctly rounded (Part 0c); no Rust bench | 3.97 µs |
| `texture/cache_lookup_1000` | M6 (`gpu`): 1,000 bind-group lookups in a TextureCache of 256 ids, every one a hit; no Rust bench | 11.47 µs |
| `thermo/cycle_2x100` | M5 (`thermo`): a cycle's T-s and P-v diagrams of 100 points each as lines; no Rust bench | 15.38 µs |
| `thermo/flux_32x32` | M5 (`thermo`): a 32 × 32 ushma heat-flux field as arrows (3 lines each); no Rust bench | 215.38 µs |
| `thermo/flux_uniform_32x32` | 2.0.1 (audit M6): the same field with every flux (1/3, 1/7), each magnitude tying the largest; no Rust bench | 183.44 µs |
| `thermo/grid_32x32` | M5 (`thermo`): a 32 × 32 ushma thermal grid as a heat-map mesh; no Rust bench | 134.44 µs |
| `thermo/network_32` | M5 (`thermo`): a 32-node ring network (correctly rounded cos and sin); no Rust bench | 11.46 µs |
| `thermo/profile_100` | M5 (`thermo`): a 100-sample temperature profile as 99 lines; no Rust bench | 10.13 µs |
