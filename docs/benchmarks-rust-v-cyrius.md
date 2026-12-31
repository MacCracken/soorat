# Benchmarks: Rust 1.2.0 vs Cyrius

> **Generated** by `python3 -I -B scripts/bench_record.py .`; `--check` gates it (port plan §4 step 7, §7).
> Speed is measured, not gated (port plan §0.1, §11): a slow row is a finding to file with its numbers.

**Rust column:** `rust-old/bench-history.csv`, run `2026-11-15T21:19:13Z` at `7f3213a`: the 1.2.0 release run (plan §4 step 8), criterion medians.

**Cyrius column:** `bench-history.csv` at the repository root (`timestamp,commit,branch,benchmark,estimate_ns`, as the Rust history), its latest run: `2026-12-04T09:53:38Z` at `9cc4e7c+wip`, `cyrius bench` means. `scripts/bench_record.py . --append <cyrius bench log>` adds a run.

**35 Rust benches:** 35 twinned, 0 not applicable, 0 pending, 0 missing. Milestones done (plan §14): M0, M1, M2, M3, M4, M5, M6, M7, M8, M9, M10.

| Rust bench | Milestone | Rust 1.2.0 | Cyrius twin | Cyrius | Cyrius / Rust |
|---|---|---:|---|---:|---:|
| `color/from_hex` | M1 | 1.36 ns | `color/from_hex` | 19.76 ns | 14.5× |
| `color/from_rgba8` | M1 | 3.30 ns | `color/from_rgba8` | 15.36 ns | 4.66× |
| `color/lerp` | M1 | 1.05 ns | `color/lerp` | 82.88 ns | 78.6× |
| `color/luminance` | M1 | 0.76 ns | `color/luminance` | 28.84 ns | 37.9× |
| `color/to_array` | M1 | 0.52 ns | `color/to_array` | 4.91 ns | 9.47× |
| `sprite/create` | M2 | 2.39 ns | `sprite/create` | 37.38 ns | 15.7× |
| `sprite/create_full_builder` | M2 | 3.54 ns | `sprite/create_full_builder` | 43.76 ns | 12.4× |
| `sprite/center_bounds` | M2 | 0.25 ns | `sprite/center_bounds` | 28.72 ns | 113× |
| `sprite/batch_push_100` | M2 | 836.95 ns | `sprite/batch_push_100` | 4.77 µs | 5.70× |
| `sprite/batch_push_100_prealloc` | M2 | 841.34 ns | `sprite/batch_push_100_prealloc` | 4.76 µs | 5.66× |
| `sprite/batch_sort_100` | M2 | 73.57 ns | `sprite/batch_sort_100` | 320.00 ns | 4.35× |
| `sprite/batch_push_1000` | M2 | 8.31 µs | `sprite/batch_push_1000` | 48.44 µs | 5.83× |
| `sprite/batch_sort_1000` | M2 | 565.87 ns | `sprite/batch_sort_1000` | 3.40 µs | 6.01× |
| `vertex/bytemuck_cast_100` | M1 | 0.77 ns | `vertex/byte_view_100` | 1.29 ns | 1.68× |
| `vertex/quad_generation_100` | M2 | 633.72 ns | `vertex/quad_generation_100` | 5.70 µs | 9.00× |
| `pipeline/batch_to_vertices_100` | M2 | 1.19 µs | `pipeline/batch_to_vertices_100` | 5.79 µs | 4.87× |
| `pipeline/batch_to_vertices_1000` | M2 | 11.90 µs | `pipeline/batch_to_vertices_1000` | 58.13 µs | 4.88× |
| `pipeline/batch_to_vertices_rotated_100` | M2 | 1.75 µs | `pipeline/batch_to_vertices_rotated_100` | 17.78 µs | 10.2× |
| `pipeline/batch_to_vertices_into_1000` | M2 | 11.97 µs | `pipeline/batch_to_vertices_into_1000` | 58.76 µs | 4.91× |
| `debug_draw/wire_box_100` | M2 | 3.01 µs | `debug_draw/wire_box_100` | 23.57 µs | 7.84× |
| `debug_draw/wire_sphere_100` | M2 | 24.16 µs | `debug_draw/wire_sphere_100` | 208.22 µs | 8.62× |
| `debug_draw/grid_10x10` | M2 | 83.16 ns | `debug_draw/grid_10x10` | 893.00 ns | 10.7× |
| `terrain/generate_32x32` | M3 | 12.51 µs | `terrain/generate_32x32` | 102.53 µs | 8.20× |
| `terrain/generate_64x64` | M3 | 48.08 µs | `terrain/generate_64x64` | 392.68 µs | 8.17× |
| `terrain/generate_256x256` | M3 | 733.85 µs | `terrain/generate_256x256` | 6.17 ms | 8.41× |
| `animation/compute_joints_16` | M3 | 282.74 ns | `animation/compute_joints_16` | 10.29 µs | 36.4× |
| `animation/compute_joints_64` | M3 | 1.15 µs | `animation/compute_joints_64` | 41.35 µs | 35.9× |
| `animation/compute_joints_64_unsorted` | M3 | 1.55 µs | `animation/compute_joints_64_unsorted` | 42.95 µs | 27.7× |
| `animation/sample_rotation_64x32` | M3 | 3.42 µs | `animation/sample_rotation_64x32` | 55.32 µs | 16.2× |
| `primitives/sphere_32x16` | M3 | 5.84 µs | `primitives/sphere_32x16` | 31.91 µs | 5.47× |
| `screenshot/encode_png_256` | M8 | 461.65 µs | `screenshot/encode_png_256` | 8.99 ms | 19.5× |
| `shadow/directional_matrix` | M4 | 20.86 ns | `shadow/directional_matrix` | 222.00 ns | 10.6× |
| `shadow/directional_matrix_centered` | M4 | 21.53 ns | `shadow/directional_matrix_centered` | 234.00 ns | 10.9× |
| `shadow/cascade_splits_4` | M4 | 40.54 ns | `shadow/cascade_splits_4` | 923.00 ns | 22.8× |
| `shadow/point_shadow_6_faces` | M4 | 213.44 ns | `shadow/point_shadow_6_faces` | 1.19 µs | 5.58× |

## Cyrius-only benches

| Cyrius bench | What it measures | Cyrius |
|---|---|---:|
| `acoustic/balloon_32x64` | M5 (`acoustics`): a 32 × 64 directivity balloon (2,145 vertices, correctly rounded trig); no Rust bench | 1.42 ms |
| `acoustic/coupled_decay_100` | M5 (`acoustics`): the default 100-step coupled decay curve (correctly rounded exp and log10); no Rust bench | 61.55 µs |
| `acoustic/mode_pattern_32x32` | M5 (`acoustics`): a 32 × 32 goonj room-mode pattern as a height-field mesh; no Rust bench | 185.24 µs |
| `acoustic/portal` | M5 (`acoustics`): one goonj portal drawn as 7 lines; no Rust bench | 722.00 ns |
| `acoustic/pressure_slice_32x32` | M5 (`acoustics`): a 32 × 32 slice of a goonj pressure map as a heat-map mesh; no Rust bench | 167.84 µs |
| `acoustic/ray_paths_64x8` | M5 (`acoustics`): 64 goonj ray paths of 8 bounces each, drawn as 512 lines; no Rust bench | 131.21 µs |
| `color_optics/from_prakash` | M1 (`optics`): a prakash Rgb clamped and narrowed to a Color; no Rust bench | 19.17 ns |
| `color_optics/from_temperature` | M1 (`optics`): a blackbody colour through prakash's fit; no Rust bench | 446.00 ns |
| `color_optics/from_wavelength` | M1 (`optics`): a spectral colour through prakash; no Rust bench | 59.22 ns |
| `em/arrows_8x8x8` | 2.2.0 (`em`): an 8 × 8 × 8 bijli vector field as arrows (4 lines each); no Rust bench | — |
| `em/lines_20x50` | 2.2.0 (`em`): 20 field lines of 50 points; no Rust bench | — |
| `em/pattern_32x64` | 2.2.0 (`em`): a radiation pattern of 36 angles as a 32 × 64 balloon; no Rust bench | — |
| `em/slice_32x32` | 2.2.0 (`em`): a 32 × 32 bijli field slice as a heat-map mesh; no Rust bench | — |
| `env/face_mip_chain_128_srgb` | M4: a 128 × 128 sRGB face's CPU mip chain (decode, 7 box filters, encodes); no Rust bench | 1.62 ms |
| `fluid/particles_billboards_1000` | M5 (`fluids`): 1,000 pravash particles as camera-facing billboards; no Rust bench | 462.48 µs |
| `fluid/particles_quads_1000` | M5 (`fluids`): 1,000 pravash particles as velocity-coloured XZ quads; no Rust bench | 323.19 µs |
| `fluid/shallow_water_64x64` | M5 (`fluids`): a 64 × 64 pravash shallow-water surface as a height-field mesh; no Rust bench | 498.25 µs |
| `gltf/decompose_matrix_joints` | M3: spec_matrix_joints.glb's ten node matrices decomposed, each output exact and rounded once (Part 0e); no Rust bench | 3.78 µs |
| `gltf/decompose_near_tie` | M3: one node matrix whose q_x lies beside an f32 midpoint, decomposed through the exact path (signs in Q(√A0, √A1, √A2)); no Rust bench | 94.76 µs |
| `gltf/flat_normal_1000` | M3: the implicit flat normals of 1,000 random triangles, each component its exact value rounded once (Part 0e); no Rust bench (Rust wrote (0, 1, 0)) | 338.35 µs |
| `gltf/flat_normal_near_tie` | M3: one flat normal whose component lies beside an f32 midpoint, so it takes the exact path (crsum's exact sign); no Rust bench | 8.48 µs |
| `gltf/load_model_spec_ok` | 2.1.2: sr_load_gltf_model on spec_ok.glb: the two loaders' results from one reading of it, with its pieces, places and materials; no Rust bench | — |
| `gltf/load_spec_float_stress` | M3: both glTF loaders on spec_float_stress.glb (151 KB of JSON, 400 joints), spec checks included (Part 0e); no Rust bench | 11.81 ms |
| `gltf/load_spec_ok` | M3: both glTF loaders on spec_ok.glb (2.2 KB of JSON, every object type), spec checks included (Part 0e); no Rust bench | 239.74 µs |
| `json/color_from_json` | M1: a serde_json Color document, read (bayan's value tree); no Rust bench | 2.11 µs |
| `json/color_to_json` | M1: Color's serde document, written (each f32's shortest digits since 2.1.0); no Rust bench | 3.92 µs |
| `lod/select_from_positions_1000` | M1: a 4-level chain, 1,000 objects selected from their positions (the exact squared distance); no Rust bench | 40.25 µs |
| `math/compose_trs` | M1: `compose_trs` in f64, rounded once; no Rust bench (animation's joint chains call it, M3) | 184.00 ns |
| `math/look_at` | M1: `look_at` in f64, rounded once; no Rust bench (`shadow/directional_matrix` calls it, M4) | 80.80 ns |
| `math/mul_mat4` | M1: `mul_mat4` in f64, rounded once (D4 rule b); no Rust bench (`shadow/*` call it, M4) | 121.00 ns |
| `math/normal_to_basis` | M1: `normal_to_basis` in f64, rounded once; no Rust bench (acoustic and em call it, M5) | 75.76 ns |
| `math/normalize3` | M1: `normalize3` in f64, rounded once; no Rust bench | 18.62 ns |
| `math/perspective_90` | M1: `perspective_90` in f64, rounded once; no Rust bench (`shadow/point_shadow_6_faces`, M4) | 32.56 ns |
| `mesh/set_model_1000` | M6: 1,000 compose_trs models through CameraUniforms::set_model (the normal matrix exactly rounded); no Rust bench | 325.05 µs |
| `noop` | the scaffold's harness check: an empty call, i.e. loop and call overhead (tests/soorat.bcyr) | 2.38 ns |
| `pbr/brdf_lut_32x32_256` | M4 (`optics`): a 32 × 32 BRDF LUT at 256 samples a texel (prakash's integration); no Rust bench | 65.88 ms |
| `pbr/from_ior_256` | M4 (`optics`): 256 materials from an index of refraction, 1 to 4 (F0 at its correct f64, narrowed); no Rust bench | 7.90 µs |
| `render_graph/build_forward_with_effects` | M4: `forward_with_effects` built (7 passes, 8 dependencies) and dropped; no Rust bench | 2.05 µs |
| `render_graph/order_forward_with_effects` | M4: `execution_order` of `forward_with_effects` (7 passes); no Rust bench | 316.00 ns |
| `tables/f16_to_f32` | M1: binary16 → binary32 (bit manipulation); no Rust bench (environment's HDR faces, M4) | 6.95 ns |
| `tables/f32_to_f16` | M1: binary32 → binary16, ties to even; no Rust bench (environment's HDR faces, M4) | 12.96 ns |
| `tables/linear_to_srgb` | M1: sRGB encode, f32 with a correctly rounded pow; no Rust bench (environment, M4) | 230.00 ns |
| `tables/srgb8_decode` | M1: a decode-table lookup (the generated table); no Rust bench (environment, M4) | 3.58 ns |
| `tables/srgb_to_linear` | M1: sRGB decode, f32 with a correctly rounded pow; no Rust bench (environment, M4) | 221.00 ns |
| `text/draw_text_40` | M2: a 40-character line as glyph sprites, each position and size correctly rounded (Part 0c); no Rust bench | 5.80 µs |
| `texture/cache_lookup_1000` | M6 (`gpu`): 1,000 bind-group lookups in a TextureCache of 256 ids, every one a hit; no Rust bench | 17.46 µs |
| `thermo/cycle_2x100` | M5 (`thermo`): a cycle's T-s and P-v diagrams of 100 points each as lines; no Rust bench | 25.41 µs |
| `thermo/flux_32x32` | M5 (`thermo`): a 32 × 32 ushma heat-flux field as arrows (3 lines each); no Rust bench | 335.36 µs |
| `thermo/flux_uniform_32x32` | 2.0.1 (audit M6): the same field with every flux (1/3, 1/7), each magnitude tying the largest; no Rust bench | 303.48 µs |
| `thermo/grid_32x32` | M5 (`thermo`): a 32 × 32 ushma thermal grid as a heat-map mesh; no Rust bench | 156.71 µs |
| `thermo/network_32` | M5 (`thermo`): a 32-node ring network (correctly rounded cos and sin); no Rust bench | 16.35 µs |
| `thermo/profile_100` | M5 (`thermo`): a 100-sample temperature profile as 99 lines; no Rust bench | 15.66 µs |
