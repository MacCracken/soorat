# Benchmarks: Rust 1.2.0 vs Cyrius

> **Generated** by `python3 -I -B scripts/bench_record.py .`; `--check` gates it (port plan §4 step 7, §7).
> Speed is measured, not gated (port plan §0.1, §11): a slow row is a finding to file with its numbers.

**Rust column:** `rust-old/bench-history.csv`, run `2026-11-15T21:19:13Z` at `7f3213a`: the 1.2.0 release run (plan §4 step 8), criterion medians.

**Cyrius column:** `bench-history.csv` at the repository root (`timestamp,commit,branch,benchmark,estimate_ns`, as the Rust history), its latest run: `2026-12-04T08:08:31Z` at `a8891e2+wip`, `cyrius bench` means. `scripts/bench_record.py . --append <cyrius bench log>` adds a run.

**35 Rust benches:** 35 twinned, 0 not applicable, 0 pending, 0 missing. Milestones done (plan §14): M0, M1, M2, M3, M4, M5, M6, M7, M8, M9, M10.

| Rust bench | Milestone | Rust 1.2.0 | Cyrius twin | Cyrius | Cyrius / Rust |
|---|---|---:|---|---:|---:|
| `color/from_hex` | M1 | 1.36 ns | `color/from_hex` | 19.91 ns | 14.6× |
| `color/from_rgba8` | M1 | 3.30 ns | `color/from_rgba8` | 15.60 ns | 4.73× |
| `color/lerp` | M1 | 1.05 ns | `color/lerp` | 84.91 ns | 80.6× |
| `color/luminance` | M1 | 0.76 ns | `color/luminance` | 29.54 ns | 38.8× |
| `color/to_array` | M1 | 0.52 ns | `color/to_array` | 5.00 ns | 9.66× |
| `sprite/create` | M2 | 2.39 ns | `sprite/create` | 38.14 ns | 16.0× |
| `sprite/create_full_builder` | M2 | 3.54 ns | `sprite/create_full_builder` | 44.58 ns | 12.6× |
| `sprite/center_bounds` | M2 | 0.25 ns | `sprite/center_bounds` | 29.26 ns | 115× |
| `sprite/batch_push_100` | M2 | 836.95 ns | `sprite/batch_push_100` | 4.88 µs | 5.83× |
| `sprite/batch_push_100_prealloc` | M2 | 841.34 ns | `sprite/batch_push_100_prealloc` | 4.86 µs | 5.78× |
| `sprite/batch_sort_100` | M2 | 73.57 ns | `sprite/batch_sort_100` | 321.00 ns | 4.36× |
| `sprite/batch_push_1000` | M2 | 8.31 µs | `sprite/batch_push_1000` | 48.85 µs | 5.88× |
| `sprite/batch_sort_1000` | M2 | 565.87 ns | `sprite/batch_sort_1000` | 3.46 µs | 6.12× |
| `vertex/bytemuck_cast_100` | M1 | 0.77 ns | `vertex/byte_view_100` | 1.30 ns | 1.70× |
| `vertex/quad_generation_100` | M2 | 633.72 ns | `vertex/quad_generation_100` | 5.91 µs | 9.33× |
| `pipeline/batch_to_vertices_100` | M2 | 1.19 µs | `pipeline/batch_to_vertices_100` | 5.92 µs | 4.98× |
| `pipeline/batch_to_vertices_1000` | M2 | 11.90 µs | `pipeline/batch_to_vertices_1000` | 59.15 µs | 4.97× |
| `pipeline/batch_to_vertices_rotated_100` | M2 | 1.75 µs | `pipeline/batch_to_vertices_rotated_100` | 17.98 µs | 10.3× |
| `pipeline/batch_to_vertices_into_1000` | M2 | 11.97 µs | `pipeline/batch_to_vertices_into_1000` | 59.76 µs | 4.99× |
| `debug_draw/wire_box_100` | M2 | 3.01 µs | `debug_draw/wire_box_100` | 23.79 µs | 7.91× |
| `debug_draw/wire_sphere_100` | M2 | 24.16 µs | `debug_draw/wire_sphere_100` | 209.75 µs | 8.68× |
| `debug_draw/grid_10x10` | M2 | 83.16 ns | `debug_draw/grid_10x10` | 893.00 ns | 10.7× |
| `terrain/generate_32x32` | M3 | 12.51 µs | `terrain/generate_32x32` | 104.48 µs | 8.35× |
| `terrain/generate_64x64` | M3 | 48.08 µs | `terrain/generate_64x64` | 400.74 µs | 8.34× |
| `terrain/generate_256x256` | M3 | 733.85 µs | `terrain/generate_256x256` | 6.42 ms | 8.75× |
| `animation/compute_joints_16` | M3 | 282.74 ns | `animation/compute_joints_16` | 10.76 µs | 38.1× |
| `animation/compute_joints_64` | M3 | 1.15 µs | `animation/compute_joints_64` | 43.42 µs | 37.7× |
| `animation/compute_joints_64_unsorted` | M3 | 1.55 µs | `animation/compute_joints_64_unsorted` | 45.08 µs | 29.0× |
| `animation/sample_rotation_64x32` | M3 | 3.42 µs | `animation/sample_rotation_64x32` | 58.67 µs | 17.2× |
| `primitives/sphere_32x16` | M3 | 5.84 µs | `primitives/sphere_32x16` | 33.05 µs | 5.66× |
| `screenshot/encode_png_256` | M8 | 461.65 µs | `screenshot/encode_png_256` | 9.10 ms | 19.7× |
| `shadow/directional_matrix` | M4 | 20.86 ns | `shadow/directional_matrix` | 233.00 ns | 11.2× |
| `shadow/directional_matrix_centered` | M4 | 21.53 ns | `shadow/directional_matrix_centered` | 246.00 ns | 11.4× |
| `shadow/cascade_splits_4` | M4 | 40.54 ns | `shadow/cascade_splits_4` | 995.00 ns | 24.5× |
| `shadow/point_shadow_6_faces` | M4 | 213.44 ns | `shadow/point_shadow_6_faces` | 1.23 µs | 5.77× |

## Cyrius-only benches

| Cyrius bench | What it measures | Cyrius |
|---|---|---:|
| `acoustic/balloon_32x64` | M5 (`acoustics`): a 32 × 64 directivity balloon (2,145 vertices, correctly rounded trig); no Rust bench | 1.42 ms |
| `acoustic/coupled_decay_100` | M5 (`acoustics`): the default 100-step coupled decay curve (correctly rounded exp and log10); no Rust bench | 61.36 µs |
| `acoustic/mode_pattern_32x32` | M5 (`acoustics`): a 32 × 32 goonj room-mode pattern as a height-field mesh; no Rust bench | 193.29 µs |
| `acoustic/portal` | M5 (`acoustics`): one goonj portal drawn as 7 lines; no Rust bench | 727.00 ns |
| `acoustic/pressure_slice_32x32` | M5 (`acoustics`): a 32 × 32 slice of a goonj pressure map as a heat-map mesh; no Rust bench | 173.53 µs |
| `acoustic/ray_paths_64x8` | M5 (`acoustics`): 64 goonj ray paths of 8 bounces each, drawn as 512 lines; no Rust bench | 133.41 µs |
| `color_optics/from_prakash` | M1 (`optics`): a prakash Rgb clamped and narrowed to a Color; no Rust bench | 19.60 ns |
| `color_optics/from_temperature` | M1 (`optics`): a blackbody colour through prakash's fit; no Rust bench | 457.00 ns |
| `color_optics/from_wavelength` | M1 (`optics`): a spectral colour through prakash; no Rust bench | 60.15 ns |
| `env/face_mip_chain_128_srgb` | M4: a 128 × 128 sRGB face's CPU mip chain (decode, 7 box filters, encodes); no Rust bench | 1.48 ms |
| `fluid/particles_billboards_1000` | M5 (`fluids`): 1,000 pravash particles as camera-facing billboards; no Rust bench | 466.93 µs |
| `fluid/particles_quads_1000` | M5 (`fluids`): 1,000 pravash particles as velocity-coloured XZ quads; no Rust bench | 324.79 µs |
| `fluid/shallow_water_64x64` | M5 (`fluids`): a 64 × 64 pravash shallow-water surface as a height-field mesh; no Rust bench | 531.21 µs |
| `gltf/decompose_matrix_joints` | M3: spec_matrix_joints.glb's ten node matrices decomposed, each output exact and rounded once (Part 0e); no Rust bench | 3.84 µs |
| `gltf/decompose_near_tie` | M3: one node matrix whose q_x lies beside an f32 midpoint, decomposed through the exact path (signs in Q(√A0, √A1, √A2)); no Rust bench | 95.96 µs |
| `gltf/flat_normal_1000` | M3: the implicit flat normals of 1,000 random triangles, each component its exact value rounded once (Part 0e); no Rust bench (Rust wrote (0, 1, 0)) | 344.63 µs |
| `gltf/flat_normal_near_tie` | M3: one flat normal whose component lies beside an f32 midpoint, so it takes the exact path (crsum's exact sign); no Rust bench | 8.69 µs |
| `gltf/load_spec_float_stress` | M3: both glTF loaders on spec_float_stress.glb (151 KB of JSON, 400 joints), spec checks included (Part 0e); no Rust bench | 12.08 ms |
| `gltf/load_spec_ok` | M3: both glTF loaders on spec_ok.glb (2.2 KB of JSON, every object type), spec checks included (Part 0e); no Rust bench | 243.74 µs |
| `json/color_from_json` | M1: a serde_json Color document, read (bayan's value tree); no Rust bench | 2.13 µs |
| `json/color_to_json` | M1: Color's serde document, written (bayan's round-trip digits); no Rust bench | 4.01 µs |
| `lod/select_from_positions_1000` | M1: a 4-level chain, 1,000 objects selected from their positions (the exact squared distance); no Rust bench | 43.03 µs |
| `math/compose_trs` | M1: `compose_trs` in f64, rounded once; no Rust bench (animation's joint chains call it, M3) | 185.00 ns |
| `math/look_at` | M1: `look_at` in f64, rounded once; no Rust bench (`shadow/directional_matrix` calls it, M4) | 81.99 ns |
| `math/mul_mat4` | M1: `mul_mat4` in f64, rounded once (D4 rule b); no Rust bench (`shadow/*` call it, M4) | 123.00 ns |
| `math/normal_to_basis` | M1: `normal_to_basis` in f64, rounded once; no Rust bench (acoustic and em call it, M5) | 76.11 ns |
| `math/normalize3` | M1: `normalize3` in f64, rounded once; no Rust bench | 18.82 ns |
| `math/perspective_90` | M1: `perspective_90` in f64, rounded once; no Rust bench (`shadow/point_shadow_6_faces`, M4) | 33.13 ns |
| `mesh/set_model_1000` | M6: 1,000 compose_trs models through CameraUniforms::set_model (the normal matrix exactly rounded); no Rust bench | 349.18 µs |
| `noop` | the scaffold's harness check: an empty call, i.e. loop and call overhead (tests/soorat.bcyr) | 2.38 ns |
| `pbr/brdf_lut_32x32_256` | M4 (`optics`): a 32 × 32 BRDF LUT at 256 samples a texel (prakash 2.15.2's integration); no Rust bench | 72.21 ms |
| `pbr/from_ior_256` | M4 (`optics`): 256 materials from an index of refraction, 1 to 4 (F0 at its correct f64, narrowed); no Rust bench | 8.31 µs |
| `render_graph/build_forward_with_effects` | M4: `forward_with_effects` built (7 passes, 8 dependencies) and dropped; no Rust bench | 2.18 µs |
| `render_graph/order_forward_with_effects` | M4: `execution_order` of `forward_with_effects` (7 passes); no Rust bench | 325.00 ns |
| `tables/f16_to_f32` | M1: binary16 → binary32 (bit manipulation); no Rust bench (environment's HDR faces, M4) | 6.96 ns |
| `tables/f32_to_f16` | M1: binary32 → binary16, ties to even; no Rust bench (environment's HDR faces, M4) | 13.40 ns |
| `tables/linear_to_srgb` | M1: sRGB encode, f32 with a correctly rounded pow; no Rust bench (environment, M4) | 237.00 ns |
| `tables/srgb8_decode` | M1: a decode-table lookup (the generated table); no Rust bench (environment, M4) | 3.67 ns |
| `tables/srgb_to_linear` | M1: sRGB decode, f32 with a correctly rounded pow; no Rust bench (environment, M4) | 226.00 ns |
| `text/draw_text_40` | M2: a 40-character line as glyph sprites, each position and size correctly rounded (Part 0c); no Rust bench | 5.93 µs |
| `texture/cache_lookup_1000` | M6 (`gpu`): 1,000 bind-group lookups in a TextureCache of 256 ids, every one a hit; no Rust bench | 18.00 µs |
| `thermo/cycle_2x100` | M5 (`thermo`): a cycle's T-s and P-v diagrams of 100 points each as lines; no Rust bench | 26.94 µs |
| `thermo/flux_32x32` | M5 (`thermo`): a 32 × 32 ushma heat-flux field as arrows (3 lines each); no Rust bench | 331.67 µs |
| `thermo/grid_32x32` | M5 (`thermo`): a 32 × 32 ushma thermal grid as a heat-map mesh; no Rust bench | 160.75 µs |
| `thermo/network_32` | M5 (`thermo`): a 32-node ring network (correctly rounded cos and sin); no Rust bench | 16.75 µs |
| `thermo/profile_100` | M5 (`thermo`): a 100-sample temperature profile as 99 lines; no Rust bench | 16.02 µs |
