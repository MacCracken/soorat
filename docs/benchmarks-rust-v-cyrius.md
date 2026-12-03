# Benchmarks: Rust 1.2.0 vs Cyrius

> **Generated** by `python3 -I -B scripts/bench_record.py .`; `--check` gates it (port plan §4 step 7, §7).
> Speed is measured, not gated (port plan §0.1, §11): a slow row is a finding to file with its numbers.

**Rust column:** `rust-old/bench-history.csv`, run `2026-11-15T21:19:13Z` at `7f3213a`: the 1.2.0 release run (plan §4 step 8), criterion medians.

**Cyrius column:** `bench-history.csv` at the repository root (`timestamp,commit,branch,benchmark,estimate_ns`, as the Rust history), its latest run: `2026-12-03T07:50:37Z` at `38ee906+wip`, `cyrius bench` means. `scripts/bench_record.py . --append <cyrius bench log>` adds a run.

**35 Rust benches:** 34 twinned, 0 not applicable, 1 pending, 0 missing. Milestones done (plan §14): M0, M1, M2, M3, M4, M5, M6, M7.

| Rust bench | Milestone | Rust 1.2.0 | Cyrius twin | Cyrius | Cyrius / Rust |
|---|---|---:|---|---:|---:|
| `color/from_hex` | M1 | 1.36 ns | `color/from_hex` | 19.49 ns | 14.3× |
| `color/from_rgba8` | M1 | 3.30 ns | `color/from_rgba8` | 14.92 ns | 4.53× |
| `color/lerp` | M1 | 1.05 ns | `color/lerp` | 80.90 ns | 76.8× |
| `color/luminance` | M1 | 0.76 ns | `color/luminance` | 27.88 ns | 36.6× |
| `color/to_array` | M1 | 0.52 ns | `color/to_array` | 4.77 ns | 9.20× |
| `sprite/create` | M2 | 2.39 ns | `sprite/create` | 36.14 ns | 15.2× |
| `sprite/create_full_builder` | M2 | 3.54 ns | `sprite/create_full_builder` | 42.74 ns | 12.1× |
| `sprite/center_bounds` | M2 | 0.25 ns | `sprite/center_bounds` | 27.94 ns | 110× |
| `sprite/batch_push_100` | M2 | 836.95 ns | `sprite/batch_push_100` | 4.66 µs | 5.56× |
| `sprite/batch_push_100_prealloc` | M2 | 841.34 ns | `sprite/batch_push_100_prealloc` | 4.66 µs | 5.54× |
| `sprite/batch_sort_100` | M2 | 73.57 ns | `sprite/batch_sort_100` | 310.00 ns | 4.21× |
| `sprite/batch_push_1000` | M2 | 8.31 µs | `sprite/batch_push_1000` | 47.34 µs | 5.70× |
| `sprite/batch_sort_1000` | M2 | 565.87 ns | `sprite/batch_sort_1000` | 3.32 µs | 5.86× |
| `vertex/bytemuck_cast_100` | M1 | 0.77 ns | `vertex/byte_view_100` | 1.20 ns | 1.56× |
| `vertex/quad_generation_100` | M2 | 633.72 ns | `vertex/quad_generation_100` | 5.65 µs | 8.91× |
| `pipeline/batch_to_vertices_100` | M2 | 1.19 µs | `pipeline/batch_to_vertices_100` | 5.67 µs | 4.77× |
| `pipeline/batch_to_vertices_1000` | M2 | 11.90 µs | `pipeline/batch_to_vertices_1000` | 56.31 µs | 4.73× |
| `pipeline/batch_to_vertices_rotated_100` | M2 | 1.75 µs | `pipeline/batch_to_vertices_rotated_100` | 17.07 µs | 9.75× |
| `pipeline/batch_to_vertices_into_1000` | M2 | 11.97 µs | `pipeline/batch_to_vertices_into_1000` | 56.64 µs | 4.73× |
| `debug_draw/wire_box_100` | M2 | 3.01 µs | `debug_draw/wire_box_100` | 22.65 µs | 7.53× |
| `debug_draw/wire_sphere_100` | M2 | 24.16 µs | `debug_draw/wire_sphere_100` | 198.74 µs | 8.22× |
| `debug_draw/grid_10x10` | M2 | 83.16 ns | `debug_draw/grid_10x10` | 854.00 ns | 10.3× |
| `terrain/generate_32x32` | M3 | 12.51 µs | `terrain/generate_32x32` | 98.50 µs | 7.87× |
| `terrain/generate_64x64` | M3 | 48.08 µs | `terrain/generate_64x64` | 379.66 µs | 7.90× |
| `terrain/generate_256x256` | M3 | 733.85 µs | `terrain/generate_256x256` | 6.00 ms | 8.18× |
| `animation/compute_joints_16` | M3 | 282.74 ns | `animation/compute_joints_16` | 10.10 µs | 35.7× |
| `animation/compute_joints_64` | M3 | 1.15 µs | `animation/compute_joints_64` | 40.55 µs | 35.2× |
| `animation/compute_joints_64_unsorted` | M3 | 1.55 µs | `animation/compute_joints_64_unsorted` | 42.15 µs | 27.1× |
| `animation/sample_rotation_64x32` | M3 | 3.42 µs | `animation/sample_rotation_64x32` | 53.75 µs | 15.7× |
| `primitives/sphere_32x16` | M3 | 5.84 µs | `primitives/sphere_32x16` | 30.27 µs | 5.19× |
| `screenshot/encode_png_256` | M8 | 461.65 µs | `screenshot/encode_png_256` — pending | — | — |
| `shadow/directional_matrix` | M4 | 20.86 ns | `shadow/directional_matrix` | 217.00 ns | 10.4× |
| `shadow/directional_matrix_centered` | M4 | 21.53 ns | `shadow/directional_matrix_centered` | 227.00 ns | 10.5× |
| `shadow/cascade_splits_4` | M4 | 40.54 ns | `shadow/cascade_splits_4` | 901.00 ns | 22.2× |
| `shadow/point_shadow_6_faces` | M4 | 213.44 ns | `shadow/point_shadow_6_faces` | 1.15 µs | 5.39× |

## Cyrius-only benches

| Cyrius bench | What it measures | Cyrius |
|---|---|---:|
| `acoustic/balloon_32x64` | M5 (`acoustics`): a 32 × 64 directivity balloon (2,145 vertices, correctly rounded trig); no Rust bench | 1.37 ms |
| `acoustic/coupled_decay_100` | M5 (`acoustics`): the default 100-step coupled decay curve (correctly rounded exp and log10); no Rust bench | 58.49 µs |
| `acoustic/mode_pattern_32x32` | M5 (`acoustics`): a 32 × 32 goonj room-mode pattern as a height-field mesh; no Rust bench | 177.73 µs |
| `acoustic/portal` | M5 (`acoustics`): one goonj portal drawn as 7 lines; no Rust bench | 697.00 ns |
| `acoustic/pressure_slice_32x32` | M5 (`acoustics`): a 32 × 32 slice of a goonj pressure map as a heat-map mesh; no Rust bench | 178.37 µs |
| `acoustic/ray_paths_64x8` | M5 (`acoustics`): 64 goonj ray paths of 8 bounces each, drawn as 512 lines; no Rust bench | 127.90 µs |
| `color_optics/from_prakash` | M1 (`optics`): a prakash Rgb clamped and narrowed to a Color; no Rust bench | 17.47 ns |
| `color_optics/from_temperature` | M1 (`optics`): a blackbody colour through prakash's fit; no Rust bench | 435.00 ns |
| `color_optics/from_wavelength` | M1 (`optics`): a spectral colour through prakash; no Rust bench | 58.36 ns |
| `env/face_mip_chain_128_srgb` | M4: a 128 × 128 sRGB face's CPU mip chain (decode, 7 box filters, encodes); no Rust bench | 1.40 ms |
| `fluid/particles_billboards_1000` | M5 (`fluids`): 1,000 pravash particles as camera-facing billboards; no Rust bench | 446.53 µs |
| `fluid/particles_quads_1000` | M5 (`fluids`): 1,000 pravash particles as velocity-coloured XZ quads; no Rust bench | 313.55 µs |
| `fluid/shallow_water_64x64` | M5 (`fluids`): a 64 × 64 pravash shallow-water surface as a height-field mesh; no Rust bench | 482.20 µs |
| `gltf/decompose_matrix_joints` | M3: spec_matrix_joints.glb's ten node matrices decomposed, each output exact and rounded once (Part 0e); no Rust bench | 3.68 µs |
| `gltf/decompose_near_tie` | M3: one node matrix whose q_x lies beside an f32 midpoint, decomposed through the exact path (signs in Q(√A0, √A1, √A2)); no Rust bench | 90.90 µs |
| `gltf/flat_normal_1000` | M3: the implicit flat normals of 1,000 random triangles, each component its exact value rounded once (Part 0e); no Rust bench (Rust wrote (0, 1, 0)) | 329.95 µs |
| `gltf/flat_normal_near_tie` | M3: one flat normal whose component lies beside an f32 midpoint, so it takes the exact path (crsum's exact sign); no Rust bench | 8.30 µs |
| `gltf/load_spec_float_stress` | M3: both glTF loaders on spec_float_stress.glb (151 KB of JSON, 400 joints), spec checks included (Part 0e); no Rust bench | 11.23 ms |
| `gltf/load_spec_ok` | M3: both glTF loaders on spec_ok.glb (2.2 KB of JSON, every object type), spec checks included (Part 0e); no Rust bench | 231.38 µs |
| `json/color_from_json` | M1: a serde_json Color document, read (bayan's value tree); no Rust bench | 2.03 µs |
| `json/color_to_json` | M1: Color's serde document, written (bayan's round-trip digits); no Rust bench | 3.85 µs |
| `lod/select_from_positions_1000` | M1: a 4-level chain, 1,000 objects selected from their positions (the exact squared distance); no Rust bench | 39.39 µs |
| `math/compose_trs` | M1: `compose_trs` in f64, rounded once; no Rust bench (animation's joint chains call it, M3) | 175.00 ns |
| `math/look_at` | M1: `look_at` in f64, rounded once; no Rust bench (`shadow/directional_matrix` calls it, M4) | 78.11 ns |
| `math/mul_mat4` | M1: `mul_mat4` in f64, rounded once (D4 rule b); no Rust bench (`shadow/*` call it, M4) | 117.00 ns |
| `math/normal_to_basis` | M1: `normal_to_basis` in f64, rounded once; no Rust bench (acoustic and em call it, M5) | 73.08 ns |
| `math/normalize3` | M1: `normalize3` in f64, rounded once; no Rust bench | 18.10 ns |
| `math/perspective_90` | M1: `perspective_90` in f64, rounded once; no Rust bench (`shadow/point_shadow_6_faces`, M4) | 31.37 ns |
| `mesh/set_model_1000` | M6: 1,000 compose_trs models through CameraUniforms::set_model (the normal matrix exactly rounded); no Rust bench | — |
| `noop` | the scaffold's harness check: an empty call, i.e. loop and call overhead (tests/soorat.bcyr) | 2.56 ns |
| `pbr/brdf_lut_32x32_256` | M4 (`optics`): a 32 × 32 BRDF LUT at 256 samples a texel (prakash 2.15.2's integration); no Rust bench | 63.72 ms |
| `pbr/from_ior_256` | M4 (`optics`): 256 materials from an index of refraction, 1 to 4 (F0 at its correct f64, narrowed); no Rust bench | 7.43 µs |
| `render_graph/build_forward_with_effects` | M4: `forward_with_effects` built (7 passes, 8 dependencies) and dropped; no Rust bench | 1.86 µs |
| `render_graph/order_forward_with_effects` | M4: `execution_order` of `forward_with_effects` (7 passes); no Rust bench | 309.00 ns |
| `tables/f16_to_f32` | M1: binary16 → binary32 (bit manipulation); no Rust bench (environment's HDR faces, M4) | 6.67 ns |
| `tables/f32_to_f16` | M1: binary32 → binary16, ties to even; no Rust bench (environment's HDR faces, M4) | 12.62 ns |
| `tables/linear_to_srgb` | M1: sRGB encode, f32 with a correctly rounded pow; no Rust bench (environment, M4) | 223.00 ns |
| `tables/srgb8_decode` | M1: a decode-table lookup (the generated table); no Rust bench (environment, M4) | 3.63 ns |
| `tables/srgb_to_linear` | M1: sRGB decode, f32 with a correctly rounded pow; no Rust bench (environment, M4) | 214.00 ns |
| `text/draw_text_40` | M2: a 40-character line as glyph sprites, each position and size correctly rounded (Part 0c); no Rust bench | 5.63 µs |
| `texture/cache_lookup_1000` | M6 (`gpu`): 1,000 bind-group lookups in a TextureCache of 256 ids, every one a hit; no Rust bench | — |
| `thermo/cycle_2x100` | M5 (`thermo`): a cycle's T-s and P-v diagrams of 100 points each as lines; no Rust bench | 24.97 µs |
| `thermo/flux_32x32` | M5 (`thermo`): a 32 × 32 ushma heat-flux field as arrows (3 lines each); no Rust bench | 325.52 µs |
| `thermo/grid_32x32` | M5 (`thermo`): a 32 × 32 ushma thermal grid as a heat-map mesh; no Rust bench | 163.32 µs |
| `thermo/network_32` | M5 (`thermo`): a 32-node ring network (correctly rounded cos and sin); no Rust bench | 16.14 µs |
| `thermo/profile_100` | M5 (`thermo`): a 100-sample temperature profile as 99 lines; no Rust bench | 15.39 µs |
