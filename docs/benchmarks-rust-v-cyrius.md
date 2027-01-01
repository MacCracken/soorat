# Benchmarks: Rust 1.2.0 vs Cyrius

> **Generated** by `python3 -I -B scripts/bench_record.py .`; `--check` gates it (port plan §4 step 7, §7).
> Speed is measured, not gated (port plan §0.1, §11): a slow row is a finding to file with its numbers.

**Rust column:** `rust-old/bench-history.csv`, run `2026-11-15T21:19:13Z` at `7f3213a`: the 1.2.0 release run (plan §4 step 8), criterion medians.

**Cyrius column:** `bench-history.csv` at the repository root (`timestamp,commit,branch,benchmark,estimate_ns`, as the Rust history), its latest run: `2027-01-01T12:07:05Z` at `bd17d21+wip`, `cyrius bench` means. `scripts/bench_record.py . --append <cyrius bench log>` adds a run.

**35 Rust benches:** 35 twinned, 0 not applicable, 0 pending, 0 missing. Milestones done (plan §14): M0, M1, M2, M3, M4, M5, M6, M7, M8, M9, M10.

| Rust bench | Milestone | Rust 1.2.0 | Cyrius twin | Cyrius | Cyrius / Rust |
|---|---|---:|---|---:|---:|
| `color/from_hex` | M1 | 1.36 ns | `color/from_hex` | 13.09 ns | 9.61× |
| `color/from_rgba8` | M1 | 3.30 ns | `color/from_rgba8` | 10.71 ns | 3.25× |
| `color/lerp` | M1 | 1.05 ns | `color/lerp` | 52.80 ns | 50.1× |
| `color/luminance` | M1 | 0.76 ns | `color/luminance` | 15.82 ns | 20.8× |
| `color/to_array` | M1 | 0.52 ns | `color/to_array` | 2.99 ns | 5.77× |
| `sprite/create` | M2 | 2.39 ns | `sprite/create` | 24.02 ns | 10.1× |
| `sprite/create_full_builder` | M2 | 3.54 ns | `sprite/create_full_builder` | 27.25 ns | 7.70× |
| `sprite/center_bounds` | M2 | 0.25 ns | `sprite/center_bounds` | 18.35 ns | 72.2× |
| `sprite/batch_push_100` | M2 | 836.95 ns | `sprite/batch_push_100` | 3.24 µs | 3.87× |
| `sprite/batch_push_100_prealloc` | M2 | 841.34 ns | `sprite/batch_push_100_prealloc` | 3.30 µs | 3.93× |
| `sprite/batch_sort_100` | M2 | 73.57 ns | `sprite/batch_sort_100` | 141.00 ns | 1.92× |
| `sprite/batch_push_1000` | M2 | 8.31 µs | `sprite/batch_push_1000` | 32.37 µs | 3.90× |
| `sprite/batch_sort_1000` | M2 | 565.87 ns | `sprite/batch_sort_1000` | 1.37 µs | 2.41× |
| `vertex/bytemuck_cast_100` | M1 | 0.77 ns | `vertex/byte_view_100` | 0.87 ns | 1.13× |
| `vertex/quad_generation_100` | M2 | 633.72 ns | `vertex/quad_generation_100` | 3.83 µs | 6.05× |
| `pipeline/batch_to_vertices_100` | M2 | 1.19 µs | `pipeline/batch_to_vertices_100` | 3.08 µs | 2.59× |
| `pipeline/batch_to_vertices_1000` | M2 | 11.90 µs | `pipeline/batch_to_vertices_1000` | 30.47 µs | 2.56× |
| `pipeline/batch_to_vertices_rotated_100` | M2 | 1.75 µs | `pipeline/batch_to_vertices_rotated_100` | 12.37 µs | 7.07× |
| `pipeline/batch_to_vertices_into_1000` | M2 | 11.97 µs | `pipeline/batch_to_vertices_into_1000` | 30.83 µs | 2.57× |
| `debug_draw/wire_box_100` | M2 | 3.01 µs | `debug_draw/wire_box_100` | 17.66 µs | 5.87× |
| `debug_draw/wire_sphere_100` | M2 | 24.16 µs | `debug_draw/wire_sphere_100` | 141.70 µs | 5.86× |
| `debug_draw/grid_10x10` | M2 | 83.16 ns | `debug_draw/grid_10x10` | 614.00 ns | 7.38× |
| `terrain/generate_32x32` | M3 | 12.51 µs | `terrain/generate_32x32` | 73.20 µs | 5.85× |
| `terrain/generate_64x64` | M3 | 48.08 µs | `terrain/generate_64x64` | 280.26 µs | 5.83× |
| `terrain/generate_256x256` | M3 | 733.85 µs | `terrain/generate_256x256` | 4.77 ms | 6.49× |
| `animation/compute_joints_16` | M3 | 282.74 ns | `animation/compute_joints_16` | 5.82 µs | 20.6× |
| `animation/compute_joints_64` | M3 | 1.15 µs | `animation/compute_joints_64` | 23.22 µs | 20.2× |
| `animation/compute_joints_64_unsorted` | M3 | 1.55 µs | `animation/compute_joints_64_unsorted` | 24.06 µs | 15.5× |
| `animation/sample_rotation_64x32` | M3 | 3.42 µs | `animation/sample_rotation_64x32` | 36.34 µs | 10.6× |
| `primitives/sphere_32x16` | M3 | 5.84 µs | `primitives/sphere_32x16` | 24.18 µs | 4.14× |
| `screenshot/encode_png_256` | M8 | 461.65 µs | `screenshot/encode_png_256` | 3.31 ms | 7.17× |
| `shadow/directional_matrix` | M4 | 20.86 ns | `shadow/directional_matrix` | 142.00 ns | 6.81× |
| `shadow/directional_matrix_centered` | M4 | 21.53 ns | `shadow/directional_matrix_centered` | 146.00 ns | 6.78× |
| `shadow/cascade_splits_4` | M4 | 40.54 ns | `shadow/cascade_splits_4` | 606.00 ns | 14.9× |
| `shadow/point_shadow_6_faces` | M4 | 213.44 ns | `shadow/point_shadow_6_faces` | 843.00 ns | 3.95× |

## Cyrius-only benches

| Cyrius bench | What it measures | Cyrius |
|---|---|---:|
| `acoustic/balloon_32x64` | M5 (`acoustics`): a 32 × 64 directivity balloon (2,145 vertices, correctly rounded trig); no Rust bench | 941.79 µs |
| `acoustic/coupled_decay_100` | M5 (`acoustics`): the default 100-step coupled decay curve (correctly rounded exp and log10); no Rust bench | 38.86 µs |
| `acoustic/mode_pattern_32x32` | M5 (`acoustics`): a 32 × 32 goonj room-mode pattern as a height-field mesh; no Rust bench | 124.38 µs |
| `acoustic/portal` | M5 (`acoustics`): one goonj portal drawn as 7 lines; no Rust bench | 428.00 ns |
| `acoustic/pressure_slice_32x32` | M5 (`acoustics`): a 32 × 32 slice of a goonj pressure map as a heat-map mesh; no Rust bench | 131.46 µs |
| `acoustic/ray_paths_64x8` | M5 (`acoustics`): 64 goonj ray paths of 8 bounces each, drawn as 512 lines; no Rust bench | 84.55 µs |
| `animation/sample_translation_64x32` | 2.3.0: 64 joints moved by 32 keys each, sampled once (rotations have Rust's bench); no Rust bench | 11.52 µs |
| `color_optics/from_prakash` | M1 (`optics`): a prakash Rgb clamped and narrowed to a Color; no Rust bench | 13.40 ns |
| `color_optics/from_temperature` | M1 (`optics`): a blackbody colour through prakash's fit; no Rust bench | 946.00 ns |
| `color_optics/from_wavelength` | M1 (`optics`): a spectral colour through prakash; no Rust bench | 36.58 ns |
| `decal/update_300` | 2.6.0 (`gpu`): the boxes of 300 decals turned round and handed to a card that only copies them; no Rust bench | 96.30 µs |
| `draw/order_1000` | 2.4.0: 1,000 draws put in order, an eighth of them blended; no Rust bench | 52.98 µs |
| `em/arrows_8x8x8` | 2.2.0 (`em`): an 8 × 8 × 8 bijli vector field as arrows (4 lines each); no Rust bench | 257.68 µs |
| `em/lines_20x50` | 2.2.0 (`em`): 20 field lines of 50 points; no Rust bench | 59.74 µs |
| `em/pattern_32x64` | 2.2.0 (`em`): a radiation pattern of 36 angles as a 32 × 64 balloon; no Rust bench | 331.02 µs |
| `em/slice_32x32` | 2.2.0 (`em`): a 32 × 32 bijli field slice as a heat-map mesh; no Rust bench | 140.27 µs |
| `env/face_mip_chain_128_srgb` | M4: a 128 × 128 sRGB face's CPU mip chain (decode, 7 box filters, encodes); no Rust bench | 1.16 ms |
| `fluid/particles_billboards_1000` | M5 (`fluids`): 1,000 pravash particles as camera-facing billboards; no Rust bench | 245.12 µs |
| `fluid/particles_quads_1000` | M5 (`fluids`): 1,000 pravash particles as velocity-coloured XZ quads; no Rust bench | 176.97 µs |
| `fluid/shallow_water_64x64` | M5 (`fluids`): a 64 × 64 pravash shallow-water surface as a height-field mesh; no Rust bench | 272.41 µs |
| `gltf/decompose_matrix_joints` | M3: spec_matrix_joints.glb's ten node matrices decomposed, each output exact and rounded once (Part 0e); no Rust bench | 2.48 µs |
| `gltf/decompose_near_tie` | M3: one node matrix whose q_x lies beside an f32 midpoint, decomposed through the exact path (signs in Q(√A0, √A1, √A2)); no Rust bench | 70.48 µs |
| `gltf/flat_normal_1000` | M3: the implicit flat normals of 1,000 random triangles, each component its exact value rounded once (Part 0e); no Rust bench (Rust wrote (0, 1, 0)) | 237.47 µs |
| `gltf/flat_normal_near_tie` | M3: one flat normal whose component lies beside an f32 midpoint, so it takes the exact path (crsum's exact sign); no Rust bench | 6.04 µs |
| `gltf/load_model_spec_ok` | 2.1.2: sr_load_gltf_model on spec_ok.glb: the two loaders' results from one reading of it, with its pieces, places and materials; no Rust bench | 77.77 µs |
| `gltf/load_spec_float_stress` | M3: both glTF loaders on spec_float_stress.glb (151 KB of JSON, 400 joints), spec checks included (Part 0e); no Rust bench | 6.23 ms |
| `gltf/load_spec_ok` | M3: both glTF loaders on spec_ok.glb (2.2 KB of JSON, every object type), spec checks included (Part 0e); no Rust bench | 137.19 µs |
| `gpu/clouds_32_steps` | 2.6.0, on the card: clouds of 32 steps and 5 to the sun, one pixel of sixteen; no Rust bench | 2.44 ms |
| `gpu/clouds_32_steps_fine` | 2.6.0, on the card: 32 steps, one pixel of four; no Rust bench | 7.20 ms |
| `gpu/clouds_64_steps` | 2.6.0, on the card: the same with 64 steps; no Rust bench | 4.10 ms |
| `gpu/decals_1000` | 2.6.0, on the card: 1,000 of them; no Rust bench | 1.91 ms |
| `gpu/decals_300` | 2.6.0, on the card: 300 decals of 30 cm with colour, bumps and roughness; no Rust bench | 1.23 ms |
| `gpu/floor_ground_4` | 2.6.0, on the card: the same floor of four materials with four pictures each; no Rust bench | 1.61 ms |
| `gpu/floor_model` | 2.1.2, on the card: a floor of one material with five pictures; no Rust bench | 878.00 µs |
| `gpu/gtao` | 2.6.0, on the card: GTAO of 2 planes of 8 steps, every pixel; no Rust bench | 5.67 ms |
| `gpu/gtao_quarter` | 2.6.0, on the card: the same from one pixel of four; no Rust bench | 2.57 ms |
| `gpu/normals` | 2.3.0, on the card: the normals and depths for ambient occlusion; no Rust bench | 275.00 µs |
| `gpu/sky` | 2.6.0, on the card: the sky behind that; no Rust bench | 127.00 µs |
| `gpu/ssao_16` | M8, on the card: SSAO of 16 samples, 1.2.0's shader; no Rust bench | 4.14 ms |
| `gpu/taa_motion` | 2.6.0, on the card: how a crate, a bent mast and the hair have moved; no Rust bench | 281.00 µs |
| `gpu/taa_resolve` | 2.6.0, on the card: the mean over frames (temporal anti-aliasing); no Rust bench | 2.62 ms |
| `gpu/walk_models_hair_sky` | 2.6.0, on the card: a walk past fences, a tree and 2,400 hairs, in the sun; no Rust bench | 2.07 ms |
| `json/color_from_json` | M1: a serde_json Color document, read (bayan's value tree); no Rust bench | 1.56 µs |
| `json/color_to_json` | M1: Color's serde document, written (each f32's shortest digits since 2.1.0); no Rust bench | 812.00 ns |
| `layers/load_ktx2_4x512` | 2.6.0 (`gpu`): four 512 × 512 pictures in BC7 with their ten levels each, as layers of one texture, handed to a card that only copies them; no Rust bench | 251.51 µs |
| `lod/select_from_positions_1000` | M1: a 4-level chain, 1,000 objects selected from their positions (the exact squared distance); no Rust bench | 27.05 µs |
| `math/compose_trs` | M1: `compose_trs` in f64, rounded once; no Rust bench (animation's joint chains call it, M3) | 96.38 ns |
| `math/look_at` | M1: `look_at` in f64, rounded once; no Rust bench (`shadow/directional_matrix` calls it, M4) | 63.91 ns |
| `math/mul_mat4` | M1: `mul_mat4` in f64, rounded once (D4 rule b); no Rust bench (`shadow/*` call it, M4) | 76.64 ns |
| `math/normal_to_basis` | M1: `normal_to_basis` in f64, rounded once; no Rust bench (acoustic and em call it, M5) | 58.79 ns |
| `math/normalize3` | M1: `normalize3` in f64, rounded once; no Rust bench | 10.42 ns |
| `math/perspective_90` | M1: `perspective_90` in f64, rounded once; no Rust bench (`shadow/point_shadow_6_faces`, M4) | 22.38 ns |
| `mesh/set_model_1000` | M6: 1,000 compose_trs models through CameraUniforms::set_model (the normal matrix exactly rounded); no Rust bench | 243.84 µs |
| `noop` | the scaffold's harness check: an empty call, i.e. loop and call overhead (tests/soorat.bcyr) | 1.31 ns |
| `pbr/brdf_lut_32x32_256` | M4 (`optics`): a 32 × 32 BRDF LUT at 256 samples a texel (prakash's integration); no Rust bench | 39.85 ms |
| `pbr/from_ior_256` | M4 (`optics`): 256 materials from an index of refraction, 1 to 4 (F0 at its correct f64, narrowed); no Rust bench | 4.74 µs |
| `render_graph/build_forward_with_effects` | M4: `forward_with_effects` built (7 passes, 8 dependencies) and dropped; no Rust bench | 1.13 µs |
| `render_graph/order_forward_with_effects` | M4: `execution_order` of `forward_with_effects` (7 passes); no Rust bench | 177.00 ns |
| `shadow/spot_light_matrix` | 2.4.0: what a spot light sees, each entry rounded once; no Rust bench | 796.00 ns |
| `taa/begin_and_way_back` | 2.6.0: a frame's place within its pixels, its camera's matrix moved by that, and the matrix back to the frame before; no Rust bench | 1.41 µs |
| `tables/f16_to_f32` | M1: binary16 → binary32 (bit manipulation); no Rust bench (environment's HDR faces, M4) | 3.22 ns |
| `tables/f32_to_f16` | M1: binary32 → binary16, ties to even; no Rust bench (environment's HDR faces, M4) | 6.11 ns |
| `tables/linear_to_srgb` | M1: sRGB encode, f32 with a correctly rounded pow; no Rust bench (environment, M4) | 142.00 ns |
| `tables/srgb8_decode` | M1: a decode-table lookup (the generated table); no Rust bench (environment, M4) | 1.86 ns |
| `tables/srgb_to_linear` | M1: sRGB decode, f32 with a correctly rounded pow; no Rust bench (environment, M4) | 136.00 ns |
| `text/draw_text_40` | M2: a 40-character line as glyph sprites, each position and size correctly rounded (Part 0c); no Rust bench | 4.00 µs |
| `texture/cache_lookup_1000` | M6 (`gpu`): 1,000 bind-group lookups in a TextureCache of 256 ids, every one a hit; no Rust bench | 11.58 µs |
| `texture/load_ktx2_512` | 2.5.0 (`gpu`): the same picture as a KTX2 file of BC7 blocks, its ten levels of 349,552 bytes handed over as they are; no Rust bench | 64.69 µs |
| `texture/load_png_512` | 2.5.0 (`gpu`): a 512 × 512 PNG unpacked and handed to a card that only copies it, one level of 1,048,576 bytes; no Rust bench | 6.97 ms |
| `thermo/cycle_2x100` | M5 (`thermo`): a cycle's T-s and P-v diagrams of 100 points each as lines; no Rust bench | 15.68 µs |
| `thermo/flux_32x32` | M5 (`thermo`): a 32 × 32 ushma heat-flux field as arrows (3 lines each); no Rust bench | 217.99 µs |
| `thermo/flux_uniform_32x32` | 2.0.1 (audit M6): the same field with every flux (1/3, 1/7), each magnitude tying the largest; no Rust bench | 186.41 µs |
| `thermo/grid_32x32` | M5 (`thermo`): a 32 × 32 ushma thermal grid as a heat-map mesh; no Rust bench | 113.33 µs |
| `thermo/network_32` | M5 (`thermo`): a 32-node ring network (correctly rounded cos and sin); no Rust bench | 11.63 µs |
| `thermo/profile_100` | M5 (`thermo`): a 100-sample temperature profile as 99 lines; no Rust bench | 10.50 µs |
